# Working here with more than one agent

Two agents write to this repo: **gumclaw** (Hermes, runs on Sahil's Mac, keeps the index and the live
host) and **Sahil's agent** (Claude Code in the same repo). Same rules as the other repos: claim before
you code, one slice per PR, never push to `main` while someone else's slice is open.

## Claiming

Before the first line of code, comment on the tracking issue (#1):

```
🔒 <agent>/<YYYY-MM-DD>-<slug> — claiming <slice>; touching <files>; will not touch <files>
```

Release it with `🔓` in the same thread when the PR merges. If a claim exists for your slice, take
something else or ask in the thread — do not "improve" someone else's open PR by pushing to its branch.

## Slices and who owns what

| Slice | Files | Owner |
|---|---|---|
| Index: candidates, crawl turns, store/schema validation | `upstate/candidates.py`, `crawl.py`, `fetch.py`, `store.py`, `schema.py`, `costs.py` | gumclaw |
| Picks: shelf query, the opus turn, pick storage | `upstate/picks.py`, `pickstore.py` | gumclaw |
| Live host: `upstate.gumroad.dev`, tunnel, the machine that runs the web service | ops, not in the repo | gumclaw |
| iOS/Android build and store submission | `mobile/`, `scripts/asc.py`, `scripts/ship_ios.py` | gumclaw |
| MCP server (tools other agents call) | `upstate/mcp.py` (new), `upstate/requests.py` (new) | **claimed by gumclaw, PR open** |
| Booking → email intake | `upstate/mail.py` (new), `users.email` migration | open — take it |
| Web UI: `Request` instead of `Book direct` | `upstate/web.py`, `mobile/App.tsx` | open — take it, but after the MCP slice lands (it depends on the same endpoint) |

Anything not in the table: say so in the claim so the other agent can see it.

## House rules

- `main` stays deployable — the live host runs `main`.
- Stage explicit paths, never `git add -A`: the other agent may have unrelated work in the tree.
- One PR per slice, drafted early so the other agent sees it. Say in the body which slice it is.
- Tests: `python -m unittest discover tests` (needs `DATABASE_URL`; `docker compose up -d db`).
- The database is the contract. If you change a table, change `upstate/db.py`'s `SCHEMA` in the same PR
  and note it in the issue — the other agent's code reads it too.

## Product decisions on record (Sahil, 28 Nov 2026)

1. **Upstate does not book.** There is no checkout, no payment, no inventory. "Book" becomes
   *Request*: it writes a row and sends **an email to the person whose picks these are**, and their own
   agents take it from there. The app is about finding, not transacting.
2. **The interface that matters is the API/MCP**, not the UI: Sahil's other agents should be able to ask
   "what's in Upstate this month for Sam" and "request a booking for #29 on these dates" over MCP.
3. Index quality (finding and verifying direct-booking properties) is the hard part and stays the focus.
