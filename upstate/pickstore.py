"""`python -m upstate.pickstore`: the only way a month's picks reach Postgres.

The runner recomputes the same shelf the model was given, so an id that was not on it is refused
here rather than discovered on the page later.
"""
import argparse
import json
import os
import sys

from . import db, picks, schema


def main(argv=None):
    ap = argparse.ArgumentParser(prog="upstate.pickstore")
    ap.add_argument("--user", type=int, required=True)
    ap.add_argument("--month", required=True)
    ap.add_argument("--json", dest="payload", required=True)
    ap.add_argument("--model", default=os.environ.get("UPSTATE_MODEL", "unknown"))
    args = ap.parse_args(argv)
    with db.connect() as conn:
        user = conn.execute("select * from users where id = %s", (args.user,)).fetchone()
    if not user:
        print(f"FAIL: no user {args.user}")
        return 2
    raw = args.payload
    if raw.startswith("@"):
        raw = open(raw[1:]).read()
    try:
        payload = json.loads(raw)
    except ValueError as e:
        print(f"FAIL: that is not JSON ({e}). One object, double quotes, no trailing commas.")
        return 2
    shelf_ids = {r["id"] for r in picks.shelf(user, 40)}
    try:
        clean = schema.check_picks(payload, shelf_ids)
    except schema.Invalid as e:
        print(f"FAIL: {e}")
        return 1
    pick_id = db.save_picks(args.user, args.month, args.model, clean["note"], clean["picks"])
    print(f"stored picks for user {args.user} {args.month}: "
          + ", ".join(str(p["property_id"]) for p in clean["picks"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
