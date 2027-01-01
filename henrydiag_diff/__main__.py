"""Command line entry point."""
import argparse
import json
import sys
from .core import SnapshotError, compare, read_snapshot

def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare exported, read-only OBD snapshots.")
    parser.add_argument("before", help="Before snapshot JSON")
    parser.add_argument("after", help="After snapshot JSON")
    args = parser.parse_args(argv)
    try:
        result = compare(read_snapshot(args.before), read_snapshot(args.after))
        print(json.dumps(result, indent=2, allow_nan=False, ensure_ascii=True))
        return 0
    except SnapshotError as exc:
        print(f"Comparison refused: {exc}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
