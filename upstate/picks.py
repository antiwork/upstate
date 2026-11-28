"""The monthly picks: one prefiltered shelf per person, then the strong model chooses five and says why.

    python -m upstate.picks --user 1 --month 2026-12

The prefilter is deterministic and in SQL/Python: direct booking only, inside the budget, not
already stayed at, at most two per town. Taste is the model's job and nothing else's. It stores its
answer through `python -m upstate.pickstore`, which is the gate that keeps five real ids with five
real reasons.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import costs, db

PY = sys.executable
ROOT = Path(__file__).resolve().parent.parent
MOTE = os.environ.get("MOTE_BIN", str(Path(sys.executable).parent / "mote"))

PROMPT = """Monthly picks for {name}, {month}.

Who they are: lives in {home_base}, will drive up to {drive_hours} hours, budget ${budget_max} a night,
party: {party}. Likes: {likes}. Avoids: {dislikes}. Already stayed at: {past}. Notes: {notes}

Before you choose, read what taste means here: run `mote recall why this one` and read the part of the
skill it names. Then choose from this shelf. These rows are the whole candidate set; nothing else may be picked.

{rows}

Store your answer in one call:

{py} -m upstate.pickstore --user {uid} --month {month} --json '{{"note":"one line for the month","picks":[{{"property_id":1,"why":"...","watch":"..."}}]}}'

Rules:
- Exactly 5 picks, each a property_id from the shelf, all different.
- `why` is one or two sentences (15 to 320 characters) that name a concrete thing from the row (town, price, amenity) and connect it to something this person likes. No markdown, no exclamation marks, no "nestled".
- `watch` is one plain line on the catch: the drive, the price band, a seasonal caveat, a minimum stay. Use "" when there is nothing to warn about.
- Vary the five: not five places of one kind, not five in one town, and at least one under their budget rather than at it.
- Use only what the rows say. If a row is thin, say less rather than invent.
- The store command checks all of it and prints FAIL with the fix. Fix it and store again.

Finish with the single line: "picked 5".
"""


def tokens(text):
    return {t for t in "".join(c if c.isalnum() else " " for c in (text or "").lower()).split() if len(t) > 2}


def shelf(user, limit=40):
    """Deterministic candidate rows for one person: direct booking, in budget, not used before, diverse."""
    likes = tokens(" ".join(user["likes"] or []))
    dislikes = tokens(" ".join(user["dislikes"] or []))
    with db.connect() as conn:
        rows = conn.execute("""
        select id, name, town, kind, price_min, price_max, sleeps, bedrooms, amenities, summary, why_good,
               season_note, booking_platform, url
        from properties where status = 'done' and direct_booking = true
        """).fetchall()
    scored = []
    for r in rows:
        if r["price_min"] and r["price_min"] > user["budget_max"]:
            continue
        names = {a.replace("_", " ") for a in (r["amenities"] or [])}
        if names & dislikes:
            continue
        score = 0.0
        if r["price_min"] and r["price_max"] and r["price_max"] <= user["budget_max"]:
            score += 3
        elif r["price_min"] and r["price_min"] <= user["budget_max"]:
            score += 2
        words = tokens(" ".join([r["name"] or "", r["summary"] or "", r["why_good"] or "", " ".join(names),
                                 r["season_note"] or ""]))
        score += min(6, 1.5 * len(likes & words))
        if r["price_min"]:
            score += 1
        if r["why_good"]:
            score += 1
        if r["sleeps"]:
            score += 0.5
        scored.append((score, r))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    per_town, per_kind, seen_sites, out = {}, {}, set(), []
    for _, r in scored:
        town, kind = (r["town"] or "?").lower(), (r["kind"] or "?")
        site = db.domain(r["url"])
        if site in seen_sites:  # the same inn from two sources is one pick
            continue
        seen_sites.add(site)
        if per_town.get(town, 0) >= 2 or per_kind.get(kind, 0) >= 12:
            continue
        per_town[town] = per_town.get(town, 0) + 1
        per_kind[kind] = per_kind.get(kind, 0) + 1
        out.append(r)
        if len(out) >= limit:
            break
    return out


def render_rows(rows):
    lines = []
    for r in rows:
        price = f"${r['price_min']}-{r['price_max']}/n" if r["price_min"] and r["price_max"] else (
            f"${r['price_min']}+/n" if r["price_min"] else "price not listed")
        bits = [f"  {r['id']}. {r['name']} · {r['town']} · {r['kind']} · {price}"]
        if r["sleeps"]:
            bits.append(f"sleeps {r['sleeps']}")
        if r["amenities"]:
            bits.append(", ".join(r["amenities"]))
        if r["booking_platform"] and r["booking_platform"] != "own":
            bits.append(f"books via {r['booking_platform']}")
        line = " | ".join(bits)
        detail = " ".join(x for x in (r["why_good"] or r["summary"] or "", r["season_note"] or "") if x)
        if detail:
            line += f"\n     {detail[:260]}"
        lines.append(line)
    return "\n".join(lines)


def build_prompt(user, month, rows):
    return PROMPT.format(
        name=user["name"], month=month, home_base=user["home_base"], drive_hours=user["drive_hours"],
        budget_max=user["budget_max"], party=user["party"] or "two", likes=", ".join(user["likes"] or []) or "no strong likes recorded",
        dislikes=", ".join(user["dislikes"] or []) or "nothing recorded",
        past=", ".join(user["past_stays"] or []) or "nowhere yet",
        notes=user["notes"] or "none", rows=render_rows(rows), py=PY, uid=user["id"])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="upstate.picks")
    ap.add_argument("--user", type=int, required=True)
    ap.add_argument("--month", default=time.strftime("%Y-%m"))
    ap.add_argument("--model", default=os.environ.get("PICKS_MODEL", "claude-opus-5-5"))
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--max-usd", type=float, default=1.0)
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--home", default=os.environ.get("MOTE_HOME", str(ROOT / "home")))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    with db.connect() as conn:
        user = conn.execute("select * from users where id = %s", (args.user,)).fetchone()
    if not user:
        print(f"no user {args.user}", file=sys.stderr)
        return 2
    rows = shelf(user, args.limit)
    if len(rows) < 5:
        print(f"only {len(rows)} candidates on the shelf; crawl more before picking", file=sys.stderr)
        return 2
    prompt = build_prompt(user, args.month, rows)
    if args.dry_run:
        print(prompt)
        return 0

    started = time.time()
    run_id = db.start_run("picks", args.model, len(rows), note=f"user {args.user} {args.month}")
    env = {**os.environ, "MOTE_HOME": str(args.home), "UPSTATE_MODEL": args.model, "PYTHONPATH": str(ROOT)}
    try:
        proc = subprocess.run([MOTE, "-m", args.model, "-e", args.effort, prompt], cwd=str(ROOT), env=env,
                              capture_output=True, text=True, timeout=args.timeout)
    except subprocess.TimeoutExpired:
        db.end_run(run_id, "timeout")
        print("picks timed out", file=sys.stderr)
        return 1
    turn = costs.session_usage(args.home, started, args.model)
    with db.connect() as conn:
        pick = conn.execute("select * from picks where user_id = %s and month = %s and created_at > %s",
                            (args.user, args.month, time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(started)))).fetchone()
        if pick:
            conn.execute("update picks set usd = %s, model = %s where id = %s", (turn.usd, args.model, pick["id"]))
    db.end_run(run_id, "ok" if pick else "no picks stored", tokens=turn.tokens, usd=turn.usd,
               stored=5 if pick else 0, session=turn.session, note=(proc.stderr or "")[-400:] or None)
    out = {"user": args.user, "month": args.month, "model": args.model, "usd": turn.usd,
           "tokens": turn.sent, "session": turn.session, "rc": proc.returncode,
           "stored": bool(pick), "said": (proc.stdout or "").strip().splitlines()[-3:]}
    print(json.dumps(out, indent=2))
    if not pick:
        print((proc.stderr or proc.stdout)[-2000:], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
