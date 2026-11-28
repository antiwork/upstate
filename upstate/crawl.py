"""The crawl: batches of candidates, one mote turn each, resumable, under a dollar and token cap.

    python -m upstate.crawl --turns 4 --batch 6 --max-usd 1.50

Each turn is a fresh session with a fresh context, so its cost is the batch and not the whole index.
Anything the turn did not store goes back to the queue (`release`), and a turn that dies takes at
most one batch with it. The cheap model does this: it is page-to-JSON, not taste.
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

PROMPT = """Index batch {run}-{n}: {count} candidate stays for the Upstate index.

Candidates, in order:
{rows}

For each one, in order:

1. Read the page: `{py} -m upstate.page {first}` (and the right id for the others). It prints the site as text and costs nothing.
2. Decide whether it is a real stay that can be booked DIRECTLY: its own site takes the booking, with a booking engine, a phone number, an email or a request form. Reject it with `{py} -m upstate.store <id> --reject "<one line>"` when the site is only a listing on Airbnb, VRBO or Booking.com, when it is a property manager's catalogue rather than this one place, when it does not rent to guests, when the only price is on an OTA, or when the page did not load.
3. If it is a fit, store it: `{py} -m upstate.store <id> --json '<object>'`.
   The object: {{"name","kind"(one of cabin inn lodge house farmstay glamping bnb motel cottage),"town","url","booking_url","contact","direct_booking":true,"booking_platform"(own ownerrez lodgify beds24 guesty square airbnb vrbo booking),"price_min","price_max"(USD a night, integers),"sleeps","bedrooms","amenities"(hot_tub sauna fireplace pets pool lake river hiking wifi kitchen ac ev),"summary"(under 300 chars: what it is),"why_good"(under 300 chars: why someone would want it),"season_note","evidence":{{"direct":"a quote from the page","price":"a quote"}}}}
   The store command checks that each evidence quote is in the page, and that every amenity you list is said on the page. It prints FAIL with the fix; fix it and store again. Never invent a price, an amenity or a quote: leave the field out instead.
4. Then the next candidate. One store command per property, and no report until every candidate is stored or rejected.

Finish with exactly one line: "stored A, rejected B".
"""


def build_prompt(rows, run, n):
    lines = []
    for r in rows:
        town = r["town"] or "town unknown"
        lines.append(f"  {r['id']}. {r['name']} — {town} — {r['url']}")
    return PROMPT.format(run=run, n=n, count=len(rows), rows="\n".join(lines), py=PY, first=rows[0]["id"])


def run_turn(prompt, model, effort, home, timeout):
    env = {**os.environ, "MOTE_HOME": str(home), "UPSTATE_MODEL": model, "PYTHONPATH": str(ROOT)}
    started = time.time()
    proc = subprocess.run([MOTE, "-m", model, "-e", effort, prompt], cwd=str(ROOT), env=env,
                          capture_output=True, text=True, timeout=timeout)
    turn = costs.session_usage(home, started, model)
    turn.stdout, turn.stderr, turn.rc = proc.stdout, proc.stderr, proc.returncode
    return turn


def main(argv=None):
    ap = argparse.ArgumentParser(prog="upstate.crawl")
    ap.add_argument("--turns", type=int, default=1)
    ap.add_argument("--batch", type=int, default=6)
    ap.add_argument("--model", default=os.environ.get("INDEX_MODEL", "claude-haiku-5-5"))
    ap.add_argument("--effort", default="low")
    ap.add_argument("--max-usd", type=float, default=2.0)
    ap.add_argument("--max-tokens", type=int, default=2_000_000)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--region", default=None)
    ap.add_argument("--home", default=os.environ.get("MOTE_HOME", str(ROOT / "home")))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    budget = costs.Budget(args.max_usd, args.max_tokens)
    run = time.strftime("%Y%m%d-%H%M%S")
    summary = {"run": run, "model": args.model, "turns": [], "stopped": ""}
    os.environ["UPSTATE_MODEL"] = args.model

    for n in range(1, args.turns + 1):
        ok, why = budget.left()
        if not ok:
            summary["stopped"] = why
            break
        rows = db.claim(args.batch, args.region)
        if not rows:
            summary["stopped"] = "queue empty"
            break
        prompt = build_prompt(rows, run, n)
        if args.dry_run:
            print(prompt)
            db.release([r["id"] for r in rows], why="dry run")
            break
        before = db.pending(args.region)
        run_id = db.start_run("crawl", args.model, len(rows), note=f"batch {n}")
        try:
            turn = run_turn(prompt, args.model, args.effort, Path(args.home), args.timeout)
        except subprocess.TimeoutExpired:
            db.release([r["id"] for r in rows], why="the turn timed out")
            db.end_run(run_id, "timeout")
            summary["turns"].append({"n": n, "ids": [r["id"] for r in rows], "error": "timeout"})
            continue
        after = db.pending(args.region)
        left = [r["id"] for r in rows if (db.get_property(r["id"]) or {}).get("status") == "claimed"]
        db.release(left, why="the turn ended before this candidate was stored")
        stored = after["done"] - before["done"]
        rejected = after["rejected"] - before["rejected"]
        budget.add(turn)
        db.end_run(run_id, "ok" if turn.rc == 0 else f"exit {turn.rc}", tokens=turn.tokens, usd=turn.usd,
                   stored=stored, rejected=rejected, session=turn.session,
                   note=(turn.stderr or "")[-400:] or None)
        summary["turns"].append({"n": n, "ids": [r["id"] for r in rows], "stored": stored, "rejected": rejected,
                                 "left": left, "usd": turn.usd, "tokens": turn.sent, "session": turn.session,
                                 "rc": turn.rc, "said": (turn.stdout or "").strip().splitlines()[-1:]})
        print(json.dumps(summary["turns"][-1]))

    summary["budget"] = budget.as_dict()
    summary["queue"] = dict(db.pending(args.region))
    print(json.dumps({"summary": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
