"""`python -m upstate.store <id> --json '{...}'`: the only way an extraction reaches Postgres.

The agent writes one object per property. This command checks it against `schema.check_property`,
against the page text it was given, and then writes it or explains what to fix. A rejected page is
`--reject "<why>"`. Both are one line of output: the agent reads it and moves on.
"""
import argparse
import json
import os
import sys
import time

from . import db, fetch, schema


def main(argv=None):
    ap = argparse.ArgumentParser(prog="upstate.store")
    ap.add_argument("id", type=int)
    ap.add_argument("--json", dest="payload", help="the property object, or @file.json")
    ap.add_argument("--reject", help="why this page is not a direct-booking stay")
    args = ap.parse_args(argv)
    prop = db.get_property(args.id)
    if not prop:
        print(f"FAIL: no property {args.id}")
        return 2
    if args.reject:
        if len(args.reject.strip()) < 6:
            print("FAIL: say in one line why it is not a fit")
            return 2
        with db.connect() as conn:
            conn.execute("""update properties set status = 'rejected', reject_reason = %s, checked_at = now(),
                            claimed_at = null where id = %s""", (args.reject.strip()[:300], args.id))
        print(f"rejected {args.id}: {args.reject.strip()[:80]}")
        return 0
    if not args.payload:
        print("FAIL: give --json '<object>' or --reject '<why>'")
        return 2
    raw = args.payload
    if raw.startswith("@"):
        raw = open(raw[1:]).read()
    try:
        payload = json.loads(raw)
    except ValueError as e:
        print(f"FAIL: that is not JSON ({e}). One object, double quotes, no trailing commas.")
        return 2
    page = fetch.read_cached(str(args.id))
    if page is None:
        print(f"FAIL: no page has been read for {args.id} yet. Run `python -m upstate.page {args.id}` first.")
        return 2
    try:
        clean = schema.check_property(payload, page_text=page)
    except schema.Invalid as e:
        print(f"FAIL: {e}")
        return 1
    with db.connect() as conn:
        conn.execute("""
        update properties set name = %(name)s, url = coalesce(%(url)s, url), booking_url = %(booking_url)s,
          contact = %(contact)s, town = %(town)s, kind = %(kind)s, booking_platform = %(booking_platform)s,
          direct_booking = %(direct_booking)s, price_min = %(price_min)s, price_max = %(price_max)s,
          sleeps = %(sleeps)s, bedrooms = %(bedrooms)s, amenities = %(amenities)s, summary = %(summary)s,
          why_good = %(why_good)s, season_note = %(season_note)s, evidence = %(evidence)s,
          status = 'done', checked_at = now(), claimed_at = null, reject_reason = null,
          extract_model = %(model)s
        where id = %(id)s
        """, {**clean, "evidence": json.dumps(clean["evidence"]), "id": args.id,
              "model": os.environ.get("UPSTATE_MODEL") or "unknown"})
    print(f"stored {args.id}: {clean['name']} · {clean['town']} · direct={clean['direct_booking']}"
          f" · {clean['price_min'] or '?'}-{clean['price_max'] or '?'} · {', '.join(clean['amenities']) or 'no amenities read'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
