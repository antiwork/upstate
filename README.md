# Upstate

Monthly picks of places you can book **direct** within a few hours of a home base. A mote agent keeps
the index and makes the picks; the rest is a small Python service with Postgres in front of it.

![What Sam gets in December](docs/picks.png)

Built on [mote](https://github.com/slavingia/mote) (the harness) with Claude: the cheap model
(`claude-haiku-5-5`) reads pages into JSON, the strong one (`claude-opus-5-5`) chooses and explains.

```
OSM + curated list ──▶ properties (new) ──▶ crawl turn (mote + haiku) ──▶ properties (done) ──▶ shelf
                                                                                        │
                         picks turn (mote + opus) ◀── one person's state ◀────────────────┘
                                    │
                                    ▼
                        picks / pick_items ──▶ web page, /api/picks
```

## Live now (28 Nov 2026)

- **Web:** <https://upstate.gumroad.dev/u/1> — the December shortlist, served by this machine through a
  Cloudflare Tunnel named `upstate-web` (`upstate.gumroad.dev` → `e41ad174-….cfargotunnel.com`, proxied).
  It is a laptop behind the tunnel, so treat it as the beta host; the Terraform stack is the production one.
- **App:** `mobile/` — Expo, one list and one detail screen, reading `/api/picks?user=1`
  (screenshot: `docs/app.png`). Bundle
  `com.gumroad.upstate` (App ID `7JGSUZZVF7`), team `66LJACJ2U7`. Store copy in `mobile/STORE.md`.

## The MCP server (the surface that matters)

```sh
python -m upstate.mcp          # newline-delimited JSON-RPC on stdin/stdout
```

Four tools, all against the same tables the page reads:

| Tool | What it answers |
|---|---|
| `monthly_picks` | one person's shortlist for a month, with the reason and the thing to check |
| `search_stays` | the index filtered by region, town, price ceiling and one amenity |
| `request_booking` | records a request; **does not book** — it emails the person so their own agent can finish it |
| `pending_requests` | what was asked for, and whether the email went out |

There is no checkout, no payment and no inventory anywhere in this repo. `booking_requests` is a table
of intents; `upstate/requests.py` validates dates, party size and that the property really has a direct
booking path before a row exists. The mailer that flips a row to `sent` is `upstate/mail.py` — still
open, see the tracker.

## The four things the harness needed, and where they are

| Need | How it works here | File |
|---|---|---|
| **Scheduled runs** | `home/calendar/*.md` are cron files; `mote calendar run` runs what is due and exits, so cron/EventBridge calls it every minute. Nothing is always up. The scripts they call (`home/bin/`) live inside the home because a calendar `run:` starts there. | `home/calendar/`, `home/bin/`, `infra/` |
| **Long crawls, resumable, capped** | The queue is a Postgres table. A turn claims at most `--batch` rows, and anything it did not store goes back to `new`. A claim older than 25 min is taken back, so a killed container loses one batch. `--max-usd` and `--max-tokens` are checked before every turn. | `upstate/crawl.py`, `upstate/db.py` |
| **Structured output into Postgres** | The model never writes prose into the database: it calls `python -m upstate.store <id> --json '…'`, which validates the object, checks every evidence quote exists in the page it read, and refuses amenities the page does not say. A `FAIL` line tells it what to fix; it retries. | `upstate/schema.py`, `upstate/store.py` |
| **Per-user state** | `users` holds home base, drive hours, budget, party, likes, dislikes, past stays. The picks prompt is built from that row plus a deterministic shelf, so the model sees the same person every month. | `upstate/picks.py`, `upstate/db.py` |
| **Streaming to a client** | Not built. The page is server-rendered; `/api/picks?user=1` is there for the in-app search later. | `upstate/web.py` |

## Quick start

```sh
docker compose up -d db                       # Postgres on 5433
python3 -m venv .venv && .venv/bin/pip install -e . -e ../mote
export DATABASE_URL=postgres://upstate:upstate@127.0.0.1:5433/upstate
export ANTHROPIC_API_KEY=…                    # the only credential the agent's model needs

.venv/bin/python -m upstate.cli init
.venv/bin/python -m upstate.cli seed --region catskills      # OSM + eval/known_great.json
.venv/bin/python -m upstate.crawl --turns 4 --batch 6        # the index, 6 pages a turn
.venv/bin/python -m upstate.cli user --name Sam --home-base "New York, NY" \
     --budget 450 --likes "hot tub,wood stove,dogs" --past "Hunter,Windham"
.venv/bin/python -m upstate.picks --user 1 --month 2026-12
.venv/bin/python -m upstate.web 8080                         # http://127.0.0.1:8080/u/1
```

`mote` must be on PATH for the agents (`MOTE_BIN` overrides). The crawl prints one JSON line per turn
with the tokens and dollars it spent, and a final block with the budget and the queue.


### Building and shipping the app

```sh
cd mobile
npm install
npx expo prebuild -p ios --clean                       # generates ios/ from app.config.ts
xcodebuild -workspace ios/Upstate.xcworkspace -scheme Upstate -configuration Release \
  -destination 'generic/platform=iOS' -archivePath /tmp/Upstate.xcarchive \
  DEVELOPMENT_TEAM=66LJACJ2U7 -allowProvisioningUpdates \
  -authenticationKeyPath "$ASC_KEY_PATH" -authenticationKeyID "$ASC_KEY_ID" \
  -authenticationKeyIssuerID "$ASC_ISSUER_ID" archive
xcodebuild -exportArchive -archivePath /tmp/Upstate.xcarchive -exportPath /tmp/Upstate-export \
  -exportOptionsPlist <manual, app-store-connect, profile "Upstate App Store 2">
python3 ../scripts/ship_ios.py --ipa /tmp/Upstate-export/Upstate.ipa --version 0.1.0 --submit
```

`scripts/asc.py` is a 90-line App Store Connect client (ES256 via the `openssl` binary) and
`scripts/ship_ios.py` uploads, waits for processing, creates the version, attaches the build, fills
the listing and submits. **Apple will not let an API client create the app record itself** — that one
step is `Apps → + → New App` in the web UI.

Keeping the beta host up: the web service and the tunnel run as persistent background processes; the
LaunchAgents for making that survive a reboot are written to `~/Library/LaunchAgents/com.gumroad.upstate-*.plist`
and must be `launchctl bootstrap`ed from a normal login shell (the gateway blocks launchctl).

## What one crawl turn does

```
mote -m claude-haiku-5-5 -e low "<batch prompt>"
```

The agent gets the ids and URLs of the batch and the tools it already has (bash, read, edit). For each
candidate it runs `python -m upstate.page <id>` (the site as text, cached, no tokens), decides whether
the place takes direct bookings, and then either `--reject "<why>"` or `--json '<object>'`. The store
command is the critic: quote not in the page, amenity not on the page, a price range that does not
make sense, or a direct booking with no booking path are all refused with a fixable message.

Because each turn is a fresh session with a fresh context, cost grows with the batch, not with the
index. The prompt is ~1.3k characters; the page text is the only thing that grows.

## Photos, and a floor plan when a page has one

A travel pick without a picture is a line of text, so photos are part of the index, not a nicety. They
are **not** the model's job: a picture is a URL a page declares, and a model reading prose cannot see
one. `upstate/photos.py` reads the raw HTML (the crawl's page text has no images left in it) and takes
what the page says about itself:

1. `og:image` / `twitter:image`, the image the page chose to represent itself
2. JSON-LD `image`, which property sites use for structured data
3. `background-image` in CSS — where a WordPress theme usually hides the hero
4. `<img>` and `<picture><source>` (with `srcset` giving the widest candidate, and `data-src` for lazy ones)

Then it drops what is not a photo: anything named like a logo, sprite, icon, badge or the Squarespace
`Background.jpg` spacer; anything under 800×500; anything whose shape is not a photograph (aspect
between 0.45 and 2.6 — a 2,500×6,250 blank column wins any sort by pixels and then renders as an empty
cream field where the hero should be). Sizes are read from the file's own header (PNG, JPEG, WEBP), so
these are the real numbers, not the tag's opinion. Photos are ordered **most photograph-shaped, then
biggest**, and a property that only has small pictures falls back to a lower size floor rather than
shipping an empty card.

Each kept photo is **mirrored** to `cache/photos/` under the sha1 of its bytes and served from
`/photo/<hash>.<ext>` with `immutable` caching. The app never hotlinks a resort's server, and a photo
does not become a broken frame the day they reorganise their site.

**Floor plans.** Every page is checked for one (`floor plan`, `floorplan`, `layout`). If a page mentions
a floor plan but no image is named as one, the property is marked `floor_plan_possible` instead of
inventing a link. A site or property map (`property map`, `cabin map`, `resort plan`, `-map-` in a URL) is
captured the same way and labelled **Site map**, because for a campground that is the useful picture.

Coverage after the first backfill (28 Nov 2026, 51 stored Catskills properties):

| | |
|---|---|
| Properties with photos | **51 of 51** |
| Photos mirrored | 313 (up to 12 each) |
| With a floor plan | 0 — no Catskills property in the index publishes one |
| With a site map | 1 (Woodstock Way Hotel) |

```sh
python -m upstate.cli photos --limit 60 --per-property 12   # backfill, resumable: only rows with no photos
```

`home/bin/crawl.sh` runs it after every index turn, so anything new gets its pictures in the same cron
that found it. The same data reaches clients: `/api/picks` and the MCP `monthly_picks` / `search_stays`
tools return `photos: [{url, alt, floor_plan, site_map, width, height}]`, plus `floor_plan` and
`site_map`.

Not done yet: the mirrored files live in `cache/` on the host that runs the crawler. A real deploy needs
them in S3 (or baked into the image) with `/photo/<hash>` reading from there — the hash in the name makes
that a copy, not a rewrite.

## Picks

`upstate.picks` builds the shelf deterministically (direct booking only, in budget, not already
stayed, at most two per town, ranked by amenity overlap with the person's likes), prints it as ~40
compact rows, and asks the strong model for exactly five with a reason and a catch. The store gate
refuses ids that were not on the shelf, fewer or more than five, repeats, markdown, and one-line
reasons. Taste lives in `home/skills/monthly-picks/SKILL.md`, which the agent searches for before it
chooses.

## Eval

```sh
.venv/bin/python eval/run.py --month 2026-12
```

`eval/known_great.json` is the "places you would defend" list (the Utah-style finds, for upstate NY).
They are seeded as candidates and crawled like anything else, then a synthetic person whose likes
match them is picked for. The report separates two numbers that are usually confused:

- **coverage** — how many of the great places made it onto the shelf (an index problem)
- **recall@5** — how many of the five picks are great places (a picker problem)

## Cost

Every turn's tokens come from mote's own `.usage` files, not from a guess. `prices.json` holds dollars
per million tokens (defaults are placeholders — put your real card numbers in it); `--max-usd`
defaults to $2 per run and `--max-tokens` to 2M, and the runner refuses the next turn when either is
spent. Measured numbers from the first real run are in `NOTES.md`.

## Deploy on AWS

```sh
cd infra
terraform init
terraform apply -var 'image=<acct>.dkr.ecr.us-east-1.amazonaws.com/upstate:latest' \
                -var 'anthropic_api_key=sk-…' -var 'db_password=…'
# an account already at its VPC quota: point it at a VPC you have, two public subnets in different AZs
terraform apply -var 'vpc_id=vpc-…' -var 'subnet_ids=["subnet-…","subnet-…"]' …
```

RDS Postgres (db.t4g.micro, private), ECR, an ECS Fargate service for the web app, and two EventBridge
Scheduler rules that run the same image as one-off tasks: the crawl weekly, the picks on the 1st. The
image carries mote, the home (`calendar/`, `skills/`) and the Python service. Secrets (the model key
and the connection string) go to Secrets Manager, not into the task definition.

`terraform validate` and `terraform plan` pass. Nothing was applied: the account this was built in is
Gumroad's, at its VPC quota, and a travel product does not belong in production infrastructure. The
plan above was run against that account read-only to prove the graph; `terraform apply` on a fresh
account creates everything, ~$25/month at these sizes.

```sh
# image, from the parent folder that holds both repos
docker build --build-context mote=../mote -t upstate .
```

For local scheduling without AWS, `docker compose up` also starts a scheduler container that runs
`mote calendar run` every minute.

## What this does not do yet

- **Availability.** Prices and "book direct" come from the property's page as text. Nothing reads a
  booking widget's calendar, so a pick can be fully booked. The honest next tool is a browser
  connector for the four engines that cover most of the index (OwnerRez, Lodgify, Beds24, Guesty).
- **Scale.** A few thousand properties is a few hundred turns of six pages; the loop supports it, but
  nobody has run it at that size. OSM is a good first source and a bad only source: half the
  interesting small places are not in it.
- **JS-only sites** come back as "little text" and are rejected rather than rendered. `mote see` can
  look at one as a picture; that path is written down in the skill, used by hand, not automated.
- **Ranking learnings.** Past stays are used to exclude, not to learn taste from.
