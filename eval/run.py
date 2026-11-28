"""Does the picker surface places a person who knows the area would call great?

The set in `known_great.json` is seeded into the index as candidates, crawled like any other, and
then a synthetic person whose likes match them is picked for. Two numbers come out: how many of the
great places were even on the shelf (coverage, which the picker cannot fix) and how many of the five
picks were great places (recall, which is the picker's job).

    python eval/run.py --month 2026-12
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from upstate import db, picks, schema  # noqa: E402

KNOWN = json.loads((ROOT / "eval" / "known_great.json").read_text())
GOOD_DOMAINS = {u["url"].split("//")[1].replace("www.", "").lower() for u in KNOWN}
EVAL_USER = {
    "name": "Eval",
    "email": None,
    "home_base": "New York, NY",
    "drive_hours": 3,
    "budget_max": 650,
    "party": "two",
    "likes": ["hot tub", "sauna", "wood stove", "design", "small town", "hiking", "good coffee", "lake"],
    "dislikes": ["resort", "casino"],
    "past_stays": [],
    "notes": "books small places with their own site, avoids chains",
}


def ensure_user():
    with db.connect() as conn:
        row = conn.execute("select id from users where name = 'Eval'").fetchone()
        if row:
            return row["id"]
        return conn.execute("""
        insert into users (name, home_base, drive_hours, budget_max, party, likes, dislikes, past_stays, notes)
        values (%(name)s, %(home_base)s, %(drive_hours)s, %(budget_max)s, %(party)s, %(likes)s, %(dislikes)s,
                %(past_stays)s, %(notes)s) returning id
        """, EVAL_USER).fetchone()["id"]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="eval")
    ap.add_argument("--month", default=time.strftime("%Y-%m"))
    ap.add_argument("--model", default=os.environ.get("PICKS_MODEL", "claude-opus-5-5"))
    ap.add_argument("--no-run", action="store_true", help="grade the picks already stored")
    args = ap.parse_args(argv)
    uid = ensure_user()
    if not args.no_run:
        rc = subprocess.call([sys.executable, "-m", "upstate.picks", "--user", str(uid), "--month", args.month,
                              "--model", args.model], cwd=str(ROOT))
        if rc != 0:
            print("picks failed; nothing to grade", file=sys.stderr)
            return rc
    with db.connect() as conn:
        user = conn.execute("select * from users where id = %s", (uid,)).fetchone()
    shelf = picks.shelf(user, 40)
    domain = lambda r: (r["url"] or "").split("//")[-1].split("/")[0].replace("www.", "").lower()
    good_on_shelf = [r for r in shelf if domain(r) in GOOD_DOMAINS]
    pick, items = db.latest_picks(uid)
    good_picked = [i for i in items if domain(i) in GOOD_DOMAINS]
    onshelf = {r["id"] for r in shelf}
    clean_ids = {i["id"] for i in items} <= onshelf
    style = [i["why"] for i in items if any(w in (i["why"] or "").lower() for w in
                                            ("nestled", "hidden gem", "perfect for", "cozy getaway"))]
    concrete = [i["why"] for i in items if any(t in (i["why"] or "").lower() for t in ("$", "minute", "hour", "acres", "fireplace", "hot tub", "sauna", "trail", "lake", "village", "stove"))]
    report = {
        "month": args.month,
        "shelf": len(shelf),
        "known_great_in_index": len(good_on_shelf),
        "known_great_on_shelf": [r["name"] for r in good_on_shelf],
        "picks": [{"id": i["id"], "name": i["name"], "town": i["town"], "good": domain(i) in GOOD_DOMAINS}
                  for i in items],
        "recall_at_5": round(len(good_picked) / 5, 2),
        "share_of_shelf_greats_picked": round(len(good_picked) / max(1, len(good_on_shelf)), 2),
        "all_ids_from_shelf": clean_ids,
        "reasons_with_a_concrete_detail": f"{len(concrete)}/{len(items)}",
        "reasons_with_cliche": len(style),
        "under_budget": sum(1 for i in items if i["price_min"] and i["price_min"] <= user["budget_max"]),
        "distinct_kinds": len({i["kind"] for i in items}),
        "gated_by_schema": schema.check_picks({"picks": [{"property_id": i["id"], "why": i["why"], "watch": i["watch"] or ""} for i in items],
                                               "note": pick["note"] or ""}, onshelf) is not None if items else False,
    }
    print(json.dumps(report, indent=2))
    (ROOT / "eval" / f"report-{args.month}.json").write_text(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
