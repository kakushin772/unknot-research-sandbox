"""Offline Windows bootstrap. Only the four named upstream files are unpacked."""
from hashlib import sha256
from io import BytesIO
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile
import base64
import json
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
ZIP_HASH = "6f23fe9137065ae75e29c934c857cfb3fb3c8b42b45884a4f3482ef69ce2b626"
LEGACY_ZIP_HASH = "12d9582b5b1daca72337768720e40607a8fb165d568b9ca69ff976ee554e6bdc"
JOLT_FILES = ("godot-jolt.gdextension", "windows/godot-jolt_windows-x64_editor.dll",
              "LICENSE.txt", "THIRDPARTY.txt")


def check_space():
    for disk in {ROOT.anchor, os.environ.get("SystemDrive", "C:") + "\\"}:
        if shutil.disk_usage(disk).free < 1.0 * 2**30:
            raise SystemExit("Need at least 1 GiB free on the system and project drives.")


def jolt_payload(archive):
    """Only accept the two measured archives. Never extract arbitrary paths."""
    if not archive.is_file():
        raise SystemExit("Missing godot-jolt_v0.13.0-stable.zip. Set JOLT_ZIP to the intact archive.")
    package = archive.read_bytes()
    digest = sha256(package).hexdigest()
    if digest not in (ZIP_HASH, LEGACY_ZIP_HASH):
        raise SystemExit(f"Unexpected Jolt SHA-256 {digest}. Use the standard release asset "
                         f"godot-jolt_v0.13.0-stable.zip (SHA-256 {ZIP_HASH}).")

    # Open exactly the bytes that passed verification. The GitHub release
    # starts at addons/. The original tested ZIP had a wrapper directory.
    payload = {}
    with ZipFile(BytesIO(package)) as z:
        for name in JOLT_FILES:
            member = "addons/godot-jolt/" + name
            entries = [e for e in z.infolist() if e.filename == member or e.filename.endswith("/" + member)]
            if len(entries) != 1:
                raise SystemExit(f"Expected exactly one {member} in the verified Jolt ZIP.")
            payload[name] = z.read(entries[0])
    return payload


def prepare():
    check_space()
    if version("spherogram") != "2.4.1":
        raise SystemExit("Install the pinned Python requirements first.")
    downloads = Path.home() / "Downloads"
    archive = Path(os.getenv("JOLT_ZIP", downloads / "godot-jolt_v0.13.0-stable.zip"))
    payload = jolt_payload(archive)
    default = "Godot_v4.3-stable_mono_win64"
    godot = (os.getenv("GODOT43") or shutil.which("godot43.exe") or
             str(downloads / default / default / (default + "_console.exe")))
    if not Path(godot).is_file():
        raise SystemExit("Set GODOT43 to the Godot 4.3 x64 console executable.")
    vendor = ROOT / "addons/godot-jolt"
    for name, data in payload.items():
        dst = vendor / name
        if dst.exists():
            if dst.read_bytes() != data:
                raise SystemExit("Local Jolt files differ from the verified ZIP.")
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            with dst.open("xb") as f:
                f.write(data)
    # This source-only scene uses no imported assets. Register Jolt before
    # physics initialization on first boot without starting the editor.
    cache = ROOT / ".godot"
    cache.mkdir(exist_ok=True)
    extensions = cache / "extension_list.cfg"
    manifest = "res://addons/godot-jolt/godot-jolt.gdextension"
    if extensions.exists() and extensions.read_text().strip() != manifest:
        raise SystemExit("Unexpected extension list. Use a fresh checkout.")
    extensions.write_bytes((manifest + "\n").encode())
    return godot, cache


def launch_options(argv):
    """Only a free session, benchmark or recording test uses the selected preset."""
    import profiles
    selected = None
    if argv[:1] == ["--mode"]:
        if len(argv) < 2 or argv[1] not in profiles.MODES:
            raise ValueError("Use --mode gameplay or --mode research.")
        selected, argv = argv[1], argv[2:]
    command = argv[0] if argv else ""
    if command in ("--walk-check", "--stress") or (command in ("--check", "--check-window", "--benchmark") and selected is None):
        selected = "research"
    if command == "--record-check" and selected is None:
        selected = "research"
    return argv, selected or profiles.DEFAULT


def main():
    # The entry point uses Python isolated mode. Only import the bundled
    # protocol from this source directory, never from the caller's cwd.
    sys.path.insert(0, str(ROOT))
    import profiles
    import protocol
    raw = sys.argv[1:]
    external = None
    if raw[:1] == ["--physics"]:
        if not (len(raw) == 2 or (len(raw) == 4 and raw[2] == "--run") or
                (len(raw) == 3 and raw[2] in ("--check", "--check-window", "--record-check", "--drag-check"))):
            raise ValueError("Use --physics FILE alone or before --run CONFIG.")
        from config_store import read_config
        external = read_config(raw[1])
        raw = raw[2:]
    argv, physics_mode = launch_options(raw)
    if external:
        physics_mode = external["physics_mode"]
    changes = external["physics_overrides"] if external else {}
    mode = argv[0] if argv else ""
    expected = None
    if mode in ("--recordings", "--inspect", "--export", "--watch", "--resimulate"):
        import recording
        if len(argv) != (1 if mode == "--recordings" else 2):
            raise ValueError("Use --recordings or supply one local recording ID.")
        if mode == "--recordings":
            print(json.dumps(recording.catalog(), indent=2))
            return 0
        key = argv[1]
        if mode == "--inspect":
            print(json.dumps(recording.verify(key), indent=2))
            return 0
        if mode == "--export":
            print(recording.export(key))
            return 0
        meta = recording.metadata(key)
        physics_mode = meta["physics_mode"]
        if not meta["legacy"]:
            changes = profiles.overrides(meta["physics_profile"])
        if mode == "--resimulate":
            recording.verify(key)
            if meta["legacy"]:
                raise ValueError(f"{meta.get('legacy_version', 'R5')} recording. Use --watch or --export with this version.")
            if not meta["initial"] or meta["end_reason"] == "segment":
                raise ValueError("Continuation or split clip. Use --watch for exact state playback.")
            if meta["runtime"] != protocol.runtime():
                raise ValueError("Recording source or dependencies differ. Use --watch instead.")
            expected = key
            if meta["source"] == "agent":
                mode = "--run"
    experiment = mode in ("--run", "--verify", "--replay")
    if mode == "--release-check" and (physics_mode != "gameplay" or len(argv) != 2 or
                                      argv[1] not in ("30", "60", "144", "live")):
        raise ValueError("Use --release-check 30|60|144|live with the Gameplay preset.")
    if (experiment and len(argv) != 2) or (not experiment and mode not in ("--watch", "--resimulate", "--release-check") and argv not in (
            [], ["--switch-check"], ["--drag-check"], ["--check"], ["--check-window"], ["--benchmark"], ["--paired-benchmark"], ["--walk-check"], ["--stress"], ["--record-check"])):
        raise SystemExit("Use --physics FILE, --mode gameplay|research, --recordings, --inspect ID, --export ID, --watch ID, --resimulate ID, --record-check, --check, --check-window, --walk-check, --stress, --benchmark, --run CONFIG, --verify TRACE or --replay TRACE.")
    paired = mode == "--paired-benchmark"
    if paired:
        mode = "--benchmark"
    godot, cache = prepare()
    private = cache / "u"
    private.mkdir(exist_ok=True)
    env = dict(os.environ, APPDATA=str(private), LOCALAPPDATA=str(private),
               PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    for name in ("PYTHONPATH", "FREE_MODE_CONFIG", "KNOT_CHECK_FILE"):
        env.pop(name, None)
    info = protocol.runtime()
    env["KNOT_RUNTIME"] = json.dumps(info, separators=(",", ":"))
    env["KNOT_PAIRED"] = "1" if paired else "0"
    env["KNOT_ARCHIVE"] = "1" if mode == "--run" else "0"
    env["KNOT_TAPE"] = key if mode in ("--watch", "--resimulate") else ""
    args = [godot, "--path", str(ROOT), "--audio-driver", "Dummy",
            "--log-file", str(cache / "session.log")]
    if mode in ("--check", "--run", "--verify", "--walk-check", "--stress", "--resimulate"):
        args.append("--headless")
    else:
        args.extend(["--windowed", "--resolution", "1280x720"])
    if experiment:
        path = Path(argv[1]).resolve()
        original = None
        if expected:
            config = protocol.configuration(json.loads(meta["config_json"]))
        elif mode == "--run":
            config = protocol.configuration(protocol.read_json(path, 65536))
            if external:
                config = protocol.configuration({**config, **external})
        else:
            original = protocol.read_json(path, 16 * 1024**2)
            protocol.audit(original)
            config = original["config"]
        physics_mode = config["physics_mode"]
        changes = config.get("physics_overrides", {})
        if original and info != original["runtime"]:
            raise ValueError("Source or dependencies differ from trace.")
        encoded = json.dumps(config, separators=(",", ":")).encode()
        if len(encoded) > 22000:
            raise ValueError("Configuration exceeds 22000 encoded bytes.")
        env["FREE_MODE_CONFIG"] = base64.b64encode(encoded).decode()
        target = cache / ("replay.json" if original else "run.json")
        if path in {target.resolve(), (cache / "native.json").resolve()}:
            raise ValueError("Keep input separate from generated output.")
        args.extend(["--fixed-fps", "60", "--quit-after", "36000"])
    elif mode == "--release-check":
        if argv[1] != "live":
            args.extend(["--fixed-fps", argv[1]])
        args.extend(["--quit-after", "6000"])
    elif mode in ("--resimulate", "--record-check"):
        args.extend(["--fixed-fps", "60", "--quit-after", "1000000" if expected else "4000"])
    elif mode in ("--walk-check", "--stress"):
        args.extend(["--fixed-fps", "60", "--quit-after", "65000"])
    elif mode in ("--check", "--check-window", "--switch-check", "--drag-check"):
        args.extend(["--fixed-fps", "60", "--quit-after", "7500"])
    if mode == "--check" and os.getenv("KNOT_CHECK_FILE"):
        env["KNOT_CHECK_FILE"] = os.environ["KNOT_CHECK_FILE"]
    presets = profiles.profiles()
    presets[physics_mode] = profiles.profile(physics_mode, changes)
    env["KNOT_PROFILES"] = json.dumps(presets, separators=(",", ":"), allow_nan=False)
    env["KNOT_MODE"] = physics_mode
    args.extend(["--", sys.executable])
    if mode:
        args.append("--experiment" if experiment else mode)
    try:
        import boot_profile
        code = boot_profile.boot(args, env=env, cwd=ROOT, timeout=300 if mode == "--benchmark" else None)
    except subprocess.TimeoutExpired:
        raise ValueError("Benchmark timed out.") from None
    if code or not mode or mode == "--watch":
        return code
    log = (cache / "session.log").read_text(encoding="utf8", errors="replace")
    marker = ("RELEASE_CHECK ok" if mode == "--release-check" else
              "DRAG_CHECK ok" if mode == "--drag-check" else
              "MODE_SWITCH_RESULT ok" if mode == "--switch-check" else
              "RECORDER_RESULT ok" if mode == "--record-check" else
              "RESIMULATED " if mode == "--resimulate" else
              "STRESS_RESULT passed=76 total=76 failures=0" if mode == "--stress" else
              "WALK_RESULT passed=128 failures=0" if mode == "--walk-check" else
              "EXPERIMENT_RESULT " if experiment else "BENCHMARK_RESULT ok"
              if mode == "--benchmark" else "FREE_MODE_RESULT failures=0")
    if marker not in log or "SCRIPT ERROR" in log or "ERROR:" in log:
        raise ValueError("Engine run incomplete or failed. See .godot/session.log.")
    if experiment:
        trace = protocol.read_json(cache / "native.json", 16 * 1024**2)
        trace["certificate"] = json.loads(trace["certificate"])
        trace.update(schema=protocol.SCHEMA, runtime=info, config=config)
        for step, action in zip(trace["steps"], config["actions"], strict=True):
            step["action"] = action
        protocol.audit(trace)
        if original:
            print("REPLAY max_position_error=%.8f" % protocol.compare(original, trace))
        target.write_text(json.dumps(trace, allow_nan=False, separators=(",", ":")), encoding="utf8")
        print("AUDIT passed", target.relative_to(ROOT), profiles.validation_level(trace["physics_profile"]))
        if mode == "--run":
            if not trace.get("recording_ids"):
                raise ValueError("The experiment produced no recording.")
            print("ARCHIVED", *trace["recording_ids"])
    if expected:
        if experiment:
            actual, = trace["recording_ids"]
        else:
            actual, = (line.split()[1] for line in log.splitlines() if line.startswith("RESIMULATED "))
        print("FULL_FRAME_REPLAY", expected, actual, "max_position_error=%.8f" % recording.compare(expected, actual))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RecursionError) as error:
        sys.exit(f"Free Mode: {error}")
