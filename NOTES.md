# Notes from the first real run

All numbers below come from `python -m upstate.cli report`, which reads `agent_runs` (tokens from
mote's own `.usage` files) and the rows the store command accepted. Run on 2026-11-28, Catskills
region, `claude-haiku-5-5` for the index and `claude-opus-5-5` for the picks.

## The index

| | |
|---|---|
| Candidates seeded (`seed --region catskills`) | 139 — 127 from OSM with a website or phone, 12 curated |
| Crawl turns | 22, six candidates each, `haiku-5-5` at `effort: low` |
| Pages attempted | 128 |
| Stored (bookable direct) | **58** accepted, 51 unique after dedupe by site |
| Rejected with a reason | 70 |
| Tokens | 1.71M |
| Dollars | **$0.99** |
| Per stored property | **$0.025** |
| Per turn | 32.8 s wall, ~$0.045 |
| With a price on the page | 4 of 58 (7%) |
| With any amenity read | 25 of 58 (43%) |

The rejections are the useful half. They are specific, and they are mostly real:

- `site did not load: http 403` — 7, hotel sites behind bot walls
- `page is javascript-only, no readable content` — 6
- a summer camp for boys, a kid's camp closing in 2026, a DEC campground closed till May 2027
- `property manager catalogue, not one home`
- `hasbrouckhouse.com is a salon in Nampa, Idaho` — a URL I had wrong in the eval list; the agent caught it
- `co-op bungalow colony: bungalows are rented between members, not booked by guests`

The 403s and the javascript-only pages are the honest ceiling of a text-only reader: roughly one in
five candidates is unreachable without a browser. `mote see` handles a single one by hand; nothing
automated does yet.

## The picks

| | Sam (Brooklyn, $450, dog) | Eval person |
|---|---|---|
| Tokens | 48k | 33k |
| Dollars | **$0.41** | **$0.29** |
| Wall | 22 s | 22 s |
| Picks stored, schema-gated | 5 | 5 |

Sam's five, chosen from a 32-row shelf: Cold Spring Lodge (cabin, $145–245, dogs, creek),
Hotel Lilien (wood stove, Tannersville), The Arnold House (trails from the door, dogs),
Red Hook Country Inn (covered hot tub), Kenoza Hall (year-round hot tub, snowshoeing).
Every `watch` line says the true catch: "no price listed", "no word on dogs, ask before booking".

## Eval

`eval/known_great.json` holds seven places I would defend. After the crawl, four were on the shelf
(the other three are javascript-only or closed for the season), and the picker chose two of them:

- `recall@5` (great places among the five picks): **0.4**
- share of the great places on the shelf that were picked: **0.5**
- reasons with a concrete detail (price, minutes, amenity): **5/5**
- reasons with a cliché ("nestled", "hidden gem"): **0**

That is one run of one person: read it as a smoke test, not a benchmark. The number to move is the
shelf's — half the great places never made it into the index at all.

## What to fix next, in order

1. **Prices.** 7% of stored properties have one, because rates live in a booking widget. Without a
   price the picker has to say "price on request" and cannot honour a budget properly. A browser
   connector for the four engines that cover most of the index (OwnerRez, Lodgify, Beds24, Cloudbeds)
   is the single highest-value tool to add, and it is also the availability answer.
2. **Coverage.** OSM gives businesses with a website; it does not give the small places with only an
   Instagram. The index needs a second source (local tourism boards, the "book direct" directories)
   and the crawl rate is fine for it: ~$25 buys a thousand pages.
3. **Dedupe by domain** is done in `add_candidates` and in the shelf, after Kenoza Hall appeared
   twice from two OSM nodes.
4. **Reflection is off** (`learn_after: 0` in `home/config.json`). Each unattended batch would
   otherwise pay for one more full request to write a lesson into a home that nobody reads between
   runs. The skills are in git; turn it on for interactive work.
