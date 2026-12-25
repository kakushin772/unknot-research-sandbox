"""Start one isolated Jolt session. The engine reads solver settings at boot."""
import json
import secrets
import subprocess
from pathlib import Path


def settings(p):
    return ("[physics]\n"
            f"3d/default_gravity={float(p['gravity'])}\n"
            f"3d/run_on_separate_thread={str(p['threaded']).lower()}\n"
            f"3d/default_linear_damp={float(p['world_linear_damp'])}\n"
            f"3d/default_angular_damp={float(p['world_angular_damp'])}\n"
            f"jolt_3d/solver/position_correction={float(p['position_correction'])}\n"
            f"jolt_3d/solver/velocity_iterations={int(p['world_velocity_iterations'])}\n"
            f"jolt_3d/solver/position_iterations={int(p['world_position_iterations'])}\n"
            f"common/physics_ticks_per_second={int(p['hz'])}\n"
            f"common/max_physics_steps_per_frame={int(p['max_physics_steps'])}\n").encode()


def boot(args, *, env, cwd, timeout):
    import profiles
    cfg = Path(cwd) / "override.cfg"
    presets = json.loads(env["KNOT_PROFILES"])
    env = dict(env)
    handoff = Path(cwd) / ".godot" / ("switch-" + secrets.token_hex(12) + ".json")
    interactive = len(args[args.index("--")+1:]) == 1 or args[-1] in ("--watch", "--switch-check")
    env["KNOT_HANDOFF"] = str(handoff) if interactive else ""
    env["KNOT_RETURN"] = "0"
    while True:
        mode = env["KNOT_MODE"]
        data = settings(presets[mode]["parameters"])
        try:
            f = cfg.open("xb")
        except FileExistsError:
            raise ValueError("Another game or override.cfg is present. Use one session per checkout.") from None
        try:
            with f:
                f.write(data)
            code = subprocess.call(args, env=env, cwd=cwd, timeout=timeout)
        finally:
            if not cfg.is_symlink() and cfg.is_file() and cfg.read_bytes() == data:
                cfg.unlink()
        if not interactive or code not in (71, 72):
            return code
        if not handoff.is_file() or handoff.is_symlink() or handoff.stat().st_size > 2**20:
            raise ValueError("Missing or oversized physics mode transfer.")
        env["KNOT_MODE"] = "gameplay" if code == 71 else "research"
        transfer = json.loads(handoff.read_text(encoding="utf8"))
        next_mode = env["KNOT_MODE"]
        presets = profiles.profiles()
        presets[next_mode] = profiles.profile(next_mode, transfer["physics_overrides"])
        env["KNOT_PROFILES"] = json.dumps(presets, separators=(",", ":"), allow_nan=False)
        env["KNOT_RETURN"] = str(int(env["KNOT_RETURN"]) + 1)
        if args[-1] == "--watch":
            args = args[:-1]
            env["KNOT_TAPE"] = ""
