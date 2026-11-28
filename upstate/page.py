"""`python -m upstate.page <id>`: the page as text, for the agent to read. Costs no tokens to run."""
import argparse
import sys

from . import db, fetch


def main(argv=None):
    ap = argparse.ArgumentParser(prog="upstate.page")
    ap.add_argument("id", type=int)
    ap.add_argument("--chars", type=int, default=7000, help="how much of the page to print")
    ap.add_argument("--force", action="store_true", help="fetch again instead of reading the cache")
    args = ap.parse_args(argv)
    prop = db.get_property(args.id)
    if not prop:
        print(f"no property {args.id}", file=sys.stderr)
        return 2
    if not prop["url"]:
        print(f"{args.id} has no website in the index; there is nothing to read", file=sys.stderr)
        return 2
    text, source = fetch.page_text(str(args.id), prop["url"], force=args.force)
    if source.startswith(("http", "URLError", "Timeout", "HTTP")):
        print(f"COULD NOT READ {prop['url']}: {source}. Reject it: --reject \"site did not load: {source}\"")
        return 0
    body = text.split("\n\n", 1)[-1] if text.startswith("# ") else text
    head = f"PAGE {args.id} · {prop['name']} · {prop['url']} · {len(body):,} chars · showing {min(len(body), args.chars):,}\n"
    print(head)
    if len(body) < 500:
        print("LITTLE TEXT: this site is probably drawn by javascript. mote see <url> shows it as a picture if you need it.\n")
    print(body[:args.chars])
    if len(body) > args.chars:
        print(f"\n[... {len(body) - args.chars:,} more chars; `--chars {min(len(body), 30000)}` for more]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
