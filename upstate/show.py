"""`python -m upstate.show <id>`: one property as JSON, and the quotes it was read from."""
import argparse
import json
import sys

from . import db


def main(argv=None):
    ap = argparse.ArgumentParser(prog="upstate.show")
    ap.add_argument("id", type=int)
    ap.add_argument("--field", help="print one field only")
    args = ap.parse_args(argv)
    prop = db.get_property(args.id)
    if not prop:
        print(f"no property {args.id}", file=sys.stderr)
        return 2
    if args.field:
        print(prop.get(args.field))
        return 0
    print(json.dumps({k: (str(v) if not isinstance(v, (int, float, bool, list, dict, type(None))) else v)
                      for k, v in prop.items()}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
