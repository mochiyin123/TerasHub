"""Validate a C2 JSON intent against teras-hub.yang before using it."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "teras-hub.yang"


class InvalidIntent(ValueError):
    """Raised when the input fails parsing or schema validation."""


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise InvalidIntent(f"Duplicate JSON field: {name}")
        result[name] = value
    return result


def validate(path):
    """Return the exact validated data for C4. Fail closed on any error."""
    raw = Path(path).read_text(encoding="utf-8")
    try:
        data = json.loads(raw, object_pairs_hook=unique_object)
    except json.JSONDecodeError as error:
        raise InvalidIntent(str(error)) from error
    if not isinstance(data, dict):
        raise InvalidIntent("Expected a JSON object")
    # C2 consumes plain JSON. YANG JSON requires a qualified top-level name.
    with tempfile.TemporaryDirectory() as folder:
        instance = Path(folder) / "instance.json"
        instance.write_text(json.dumps({"teras-hub:intent": data}, allow_nan=False),
                            encoding="utf-8")
        result = subprocess.run(
            ["yanglint", "-t", "config", str(MODEL), str(instance)],
            text=True, capture_output=True, timeout=15
        )
    if result.returncode:
        raise InvalidIntent(result.stderr.strip() or result.stdout.strip() or "yanglint failed")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intent", nargs="?", type=Path, default=ROOT / "intent.json")
    parser.add_argument("--c2", type=Path, help="Optional path to Amy's c2.py")
    parser.add_argument("--mode", choices=["plan", "test", "cli"], default="plan")
    args = parser.parse_args()
    if not args.c2 and args.mode != "plan":
        parser.error("--mode test or cli requires --c2")
    try:
        data = validate(args.intent)
        print(f"VALID: {args.intent.name} matches {MODEL.name}", flush=True)
        if args.c2:
            # Use a private snapshot so later edits cannot bypass this check.
            with tempfile.TemporaryDirectory() as folder:
                snapshot = Path(folder) / "checked.json"
                snapshot.write_text(json.dumps(data, indent=2), encoding="utf-8")
                return subprocess.run([sys.executable, str(args.c2.resolve()), args.mode,
                                       "--intent", str(snapshot)]).returncode
        return 0
    except ValueError as error:
        print(f"REJECTED: {error}", file=sys.stderr)
        return 1
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"CHECK UNAVAILABLE: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
