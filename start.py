"""Offline Windows bootstrap. Only the four named upstream files are unpacked."""
from hashlib import sha256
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
ZIP_HASH = "12d9582b5b1daca72337768720e40607a8fb165d568b9ca69ff976ee554e6bdc"
JOLT_FILES = ("godot-jolt.gdextension", "windows/godot-jolt_windows-x64_editor.dll",
              "LICENSE.txt", "THIRDPARTY.txt")


def check_space():
    for disk in {ROOT.anchor, os.environ.get("SystemDrive", "C:") + "\\"}:
        if shutil.disk_usage(disk).free < 1.0 * 2**30:
            raise SystemExit("Need at least 1 GiB free on the system and project drives.")


def prepare():
    check_space()
    if version("spherogram") != "2.4.1":
        raise SystemExit("Install the pinned Python requirements first.")
    downloads = Path.home() / "Downloads"
    archive = Path(os.getenv("JOLT_ZIP", downloads / "godot-jolt_v0.13.0-stable.zip"))
    if not archive.is_file() or sha256(archive.read_bytes()).hexdigest() != ZIP_HASH:
        raise SystemExit("Expected the verified Godot Jolt v0.13.0-stable ZIP. See README.")
    default = "Godot_v4.3-stable_mono_win64"
    godot = (os.getenv("GODOT43") or shutil.which("godot43.exe") or
             str(downloads / default / default / (default + "_console.exe")))
    if not Path(godot).is_file():
        raise SystemExit("Set GODOT43 to the Godot 4.3 x64 console executable.")
    vendor = ROOT / "addons/godot-jolt"
    with ZipFile(archive) as z:
        for name in JOLT_FILES:
            entry, = [e for e in z.namelist() if e.endswith("/addons/godot-jolt/" + name)]
            dst = vendor / name
            data = z.read(entry)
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


def main():
    # The entry point uses Python isolated mode. Only import the bundled
    # protocol from this source directory, never from the caller's cwd.
    sys.path.insert(0, str(ROOT))
    import protocol
    argv = sys.argv[1:]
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
        if mode == "--resimulate":
            recording.verify(key)
            if not meta["initial"] or meta["end_reason"] == "segment":
                raise ValueError("Continuation or split clip. Use --watch for exact state playback.")
            if meta["runtime"] != protocol.runtime():
                raise ValueError("Recording source or dependencies differ. Use --watch instead.")
            expected = key
            if meta["source"] == "agent":
                mode = "--run"
    experiment = mode in ("--run", "--verify", "--replay")
    if (experiment and len(argv) != 2) or (not experiment and mode not in ("--watch", "--resimulate") and argv not in (
            [], ["--check"], ["--check-window"], ["--benchmark"], ["--walk-check"], ["--stress"], ["--record-check"])):
        raise SystemExit("Use --recordings, --inspect ID, --export ID, --watch ID, --resimulate ID, --record-check, --check, --check-window, --walk-check, --stress, --benchmark, --run CONFIG, --verify TRACE or --replay TRACE.")
    godot, cache = prepare()
    private = cache / "local-user"
    private.mkdir(exist_ok=True)
    env = dict(os.environ, APPDATA=str(private), LOCALAPPDATA=str(private),
               PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    for name in ("PYTHONPATH", "FREE_MODE_CONFIG", "KNOT_CHECK_FILE"):
        env.pop(name, None)
    env["KNOT_RUNTIME"] = json.dumps(protocol.runtime(), separators=(",", ":"))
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
        else:
            original = protocol.read_json(path, 16 * 1024**2)
            protocol.audit(original)
            config = original["config"]
        info = protocol.runtime()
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
    elif mode in ("--resimulate", "--record-check"):
        args.extend(["--fixed-fps", "60", "--quit-after", "1000000" if expected else "4000"])
    elif mode in ("--walk-check", "--stress"):
        args.extend(["--fixed-fps", "60", "--quit-after", "65000"])
    elif mode in ("--check", "--check-window"):
        args.extend(["--fixed-fps", "60", "--quit-after", "5000"])
    if mode == "--check" and os.getenv("KNOT_CHECK_FILE"):
        env["KNOT_CHECK_FILE"] = os.environ["KNOT_CHECK_FILE"]
    args.extend(["--", sys.executable])
    if mode:
        args.append("--experiment" if experiment else mode)
    try:
        code = subprocess.call(args, env=env, cwd=ROOT, timeout=300 if mode == "--benchmark" else None)
    except subprocess.TimeoutExpired:
        raise ValueError("Benchmark timed out.") from None
    if code or not mode or mode == "--watch":
        return code
    log = (cache / "session.log").read_text(encoding="utf8", errors="replace")
    marker = ("RECORDER_RESULT ok" if mode == "--record-check" else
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
        print("AUDIT passed", target.relative_to(ROOT))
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
