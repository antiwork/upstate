"""`python -m upstate <command>`: the whole thing from one command."""
import argparse
import json
import sys

from . import candidates, crawl, db, picks, report as report_mod, schema, web


def seed(args):
    rows = candidates.seed(region=args.region, limit=args.limit, curated_first=not args.no_curated)
    fresh = db.add_candidates(rows)
    print(json.dumps({"found": len(rows), "new": fresh, **db.pending(args.region)}, indent=2))


def _list(value):
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def add_user(args):
    with db.connect() as conn:
        row = conn.execute("""
        insert into users (name, email, home_base, drive_hours, budget_max, party, likes, dislikes, past_stays, notes)
        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id
        """, (args.name, args.email, args.home_base, args.drive_hours, args.budget, args.party,
              _list(args.likes), _list(args.dislikes), _list(args.past), args.notes)).fetchone()
    print(row["id"])


def stats(args):
    print(json.dumps(dict(db.pending(getattr(args, "region", None))), indent=2))


def users(args):
    with db.connect() as conn:
        for row in conn.execute("select id from users order by id").fetchall():
            print(row["id"])


def photos_cmd(args):
    """Mirror the photos of the properties that have none, and record a floor plan when the page names one."""
    from . import fetch, photos as photos_mod

    rows = db.needing_photos(region=args.region, limit=args.limit)
    for row in rows:
        text = fetch.read_cached(row["key"]) or ""
        got = photos_mod.collect(row["key"], row["url"], page_text=text, limit=args.per_property)
        if got["photos"]:
            db.save_photos(row["id"], got["photos"], got["floor_plan"], got.get("floor_plan_possible"),
                           got.get("site_map"))
        print(json.dumps({"id": row["id"], "name": row["name"], "photos": len(got["photos"]),
                          "floor_plan": bool(got["floor_plan"]), "site_map": bool(got.get("site_map")),
                          "floor_plan_possible": got.get("floor_plan_possible"),
                          "error": got.get("error")}, default=str), flush=True)
    print(json.dumps(db.photo_stats(args.region), indent=2, default=str))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="upstate")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create the tables")
    p = sub.add_parser("seed", help="add candidates from OSM and the curated list")
    p.add_argument("--region", default=None)
    p.add_argument("--limit", type=int, default=600)
    p.add_argument("--no-curated", action="store_true")
    p.set_defaults(fn=seed)

    p = sub.add_parser("stats", help="the queue: new, claimed, done, rejected")
    p.add_argument("--region", default=None)
    p.set_defaults(fn=stats)
    sub.add_parser("users", help="the ids of the people to pick for").set_defaults(fn=users)
    sub.add_parser("report", help="what the index and the runs cost and produced").set_defaults(
        fn=lambda a: print(json.dumps(report_mod.report(), indent=2, default=str)))

    p = sub.add_parser("photos", help="mirror photos (and a floor plan) for properties that have none")
    p.add_argument("--region", default=None)
    p.add_argument("--limit", type=int, default=200)
    p.add_argument("--per-property", type=int, default=8)
    p.set_defaults(fn=photos_cmd)

    p = sub.add_parser("user", help="add a person to pick for")
    p.add_argument("--name", required=True)
    p.add_argument("--email", default=None)
    p.add_argument("--home-base", required=True)
    p.add_argument("--drive-hours", type=int, default=3)
    p.add_argument("--budget", type=int, default=500)
    p.add_argument("--party", default="two")
    p.add_argument("--likes", default="")
    p.add_argument("--dislikes", default="")
    p.add_argument("--past", default="")
    p.add_argument("--notes", default="")
    p.set_defaults(fn=add_user)

    for name, fn, helptext in (("crawl", crawl.main, "run index turns over the queue"),
                               ("picks", picks.main, "monthly picks for one person"),
                               ("web", web.main, "serve the pages")):
        p = sub.add_parser(name, help=helptext)
        p.set_defaults(fn=fn, passthrough=True)

    args = ap.parse_args(argv)
    if args.cmd == "init":
        print(db.init())
        return 0
    if getattr(args, "passthrough", False):
        rest = sys.argv[2:]
        return args.fn(rest) or 0
    return args.fn(args) or 0


if __name__ == "__main__":
    raise SystemExit(main())
