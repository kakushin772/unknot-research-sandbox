"""Shared JSON reader and local-only storage for the Advanced Physics panel."""
from base64 import b64decode
import json
from pathlib import Path
import re
import stat
import sys


ROOT = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))  # The launcher runs the helper with -I.
import profiles


DIRECTORY = ROOT / "physics_configs"
LIMIT = 16384


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field in physics config.")
    return result


def _decode(raw, mode):
    if len(raw) > LIMIT:
        raise ValueError("Physics config exceeds 16 KiB.")
    obj = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    if type(obj) is not dict or set(obj) != {"physics_mode", "physics_overrides"}:
        raise ValueError("Expected exactly physics_mode and physics_overrides.")
    declared = obj["physics_mode"]
    if mode is not None and declared != mode:
        raise ValueError(f"Choose a config for {mode} mode.")
    changes = profiles.normalize(declared, obj["physics_overrides"])
    return {"physics_mode": declared, "physics_overrides": changes}


def _unlinked(info):
    return not (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def read_config(path, mode=None):
    """Read an explicit CLI file. The UI additionally confines names to DIRECTORY."""
    path = Path(path)
    info = path.lstat()
    if not _unlinked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Choose a regular, unlinked JSON file.")
    with path.open("rb") as source:
        return _decode(source.read(LIMIT + 1), mode)


def _local(name, create=False):
    if name.endswith(".json"):
        name = name[:-5]
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", name)
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", name.upper())):
        raise ValueError("Use 1-48 letters, digits, _ or - and start with a letter or digit.")
    if create:
        DIRECTORY.mkdir(exist_ok=True)
    info = DIRECTORY.lstat()
    if not _unlinked(info) or not stat.S_ISDIR(info.st_mode) or DIRECTORY.resolve() != DIRECTORY:
        raise ValueError("physics_configs must be a local folder without links.")
    return DIRECTORY / (name + ".json")


def save_config(name, mode, raw):
    data = _decode(raw, mode)
    text = json.dumps(data, indent=2, allow_nan=False, sort_keys=True) + "\n"
    with _local(name, create=True).open("xb") as dest:
        dest.write(text.encode("utf-8"))
    return data


def load_config(name, mode):
    return read_config(_local(name), mode)


def _command(args):
    action, mode, name, *payload = args
    if mode not in profiles.MODES:
        raise ValueError("Unknown physics mode.")
    # Base64 keeps quotes in JSON intact across Windows process arguments.
    if action == "save" and len(payload) == 1:
        return save_config(name, mode, b64decode(payload[0], validate=True))
    if action == "load" and not payload:
        return load_config(name, mode)
    raise ValueError("Invalid physics config command.")


if __name__ == "__main__":
    try:
        result = _command(sys.argv[1:])
    except FileExistsError:
        result = {"error": "Name in use. Choose a new name to save a copy."}
    except FileNotFoundError:
        result = {"error": "Config not found in physics_configs/."}
    except (OSError, RecursionError):
        result = {"error": "Cannot access this file. Check the local folder and permissions."}
    except (ValueError, TypeError) as exc:
        result = {"error": str(exc)[:160]}
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    sys.exit(int("error" in result))
