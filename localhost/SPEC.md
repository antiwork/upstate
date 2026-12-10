# Localhost: one-pager build spec

2026-11-28

## What it is

Localhost finds well-run, affordable houses that are not listed on Airbnb and sends three picks a month for a weekend within driving distance of home. It is a search agent over the open web, not a marketplace: booking happens on the host's own site, and Localhost never handles payments, calendars or disputes.

Version 1 serves one user and one region: a first user, home base Brooklyn, staying somewhere in the Hudson Valley or Catskills once a month. One-off trips elsewhere are out of scope; Airbnb and hotels can win those.

Name: Localhost. Domain: iocaihost.com, which reads as "localhost" when the i's are capitalized. App store name: "Localhost Travel" or the nearest available variant.

## The monthly loop

1. **Index.** A crawl agent finds direct-booking stays in the region, verifies them and stores them. It reruns weekly to add new places and refresh prices.
2. **Pick.** On the 1st of each month, a picks agent chooses three stays for an upcoming weekend, using the taste profile and whatever availability and price it can read.
3. **Deliver.** The user gets a push notification that opens three cards: photos, price, drive time, one line on why this one, and a "Book direct" link to the host's site.
4. **Respond.** The user marks each card Booked, Not for me or More like this. Every response updates the taste profile.
5. **Review.** After a stay, the app asks for a one-line verdict, which weighs most heavily in future picks.

## Scope

| In version 1 | Not in version 1 |
| --- | --- |
| Accounts by invite: email and password, passkeys; each sees only its own picks | Mail: address checks, password resets, invites by mail |
| One region, defined as a folder | Open-ended search across the whole web |
| Regional index of direct-booking stays | Host accounts, listings or onboarding |
| Three monthly picks with push delivery | Payments, booking or calendar sync |
| Signed out, a welcome page with a waitlist; behind sign-in, three screens (Picks, Property, Saved) and an Account page | Reviews, messaging |
| The Picks feed as cards or as a map, and a button on it that sends the address of a house the person knows into that region's crawl queue | Maps through a map library, a key or a new dependency |
| Feedback that shapes the next picks | Subscriptions or referral deals |
| Only houses that are not listed on Airbnb | Fetching or scraping Airbnb pages |

Defaults for the first user: drive time up to 3 hours from Brooklyn, two nights over a weekend, budget up to $400 a night, 2 adults. All four are settings, not constants, and these are examples.

## What a good stay is

The model is a house the first user found in Utah: affordable, professionally managed, no corners cut, and run like a business that predates the internet and never needed a platform.

Signals the agents look for:

- A whole house with a kitchen, bookable for two nights.
- A property manager or long-standing owner behind it, often with a dated website and a phone number.
- Aimed at older, repeat guests, not styled for social media.
- Priced below comparable houses nearby.

A property is dropped, not labelled, when it is listed on Airbnb, is shared, has no kitchen, needs three nights or more, or is not a house.

Less is more. The agent sends up to three picks, and fewer when fewer clear the bar.

## System

| Part | What it does |
| --- | --- |
| Region | A folder in the mote home with one file for home base, maximum drive time and seed queries. Adding a city means adding a folder and running the crawl. |
| Crawl agent | Finds candidates through web search, Google Places lodging listings that have their own website, local property-manager sites, and sites built on direct-booking engines such as Lodgify, Hostaway and OwnerRez. Keeps a queue file of candidates still to visit. |
| Extractor | Fetches each candidate's site and writes one Markdown file per property, through a script that rejects a record with missing fields. |
| Verifier | Scores trust from domain age, a matching Maps listing and independent reviews. Searches for the property on Airbnb and drops it if found. Drops it on any dealbreaker. |
| Picks agent | A calendar event on the 1st of the month. Finds candidates with mote recall, reads the taste notes and past stays, sets up to three picks as the display, and sends the push through Expo's push API from its shell. |
| App | Expo app that reads the display from mote serve, draws the cards, and writes each response to the client part of the state. |

**Property file:** front matter with name, town, drive time, sleeps, kitchen, minimum nights, nightly price from, booking URL, manager, source, trust score, date of the Airbnb check and date last checked. The body holds the description, photo URLs and why it fits.

**Other files:** the region file, the crawl queue, one file per month of picks with the responses, and one file per stay with the verdict. Taste lives in the agent's memory, BODY.md.

## Stack and constraints

- **App:** Expo with Expo Router, one codebase for iOS, Android and the web build at iocaihost.com.
- **Agent harness:** slavingia/mote, with one home for the whole product. Each agent is a calendar event started by cron.
- **Storage:** plain files in the mote home, under git. No database and no embeddings; search is mote recall.
- **Structured output:** mote's state. Picks are the display, one key per property. Feedback is the client part, which starts no turn and costs no tokens. The app reads and writes both through a front before mote serve, because mote serve has one key: people sign in to the front, and it gives each account a session of its own, so each reads and writes only its own state.
- **Models:** Claude. A small, fast model for extraction, which is most of the volume, and a stronger one for picks, where taste is the product.
- **External services:** a web search API, Google Places, Expo push notifications.
- **Sandbox:** the crawl runs in a container that holds only the search and Places keys, because mote runs every command and crawled pages can carry instructions.

Rules the build must follow:

- Never fetch Airbnb pages. The Airbnb check uses search results only.
- Link only to the host's own booking page, and never show a property below the trust threshold.
- When dates or prices cannot be read from a booking widget, show "from $X, check dates on site" instead of guessing.
- Every agent run logs what it fetched and stops at a cost cap set by the calling script; mote sets none.
- Nothing is hardcoded to one region or one user; both come from files in the home.
- Add no screen, feature or dependency that this page does not name.

## Build order

| Step | Build | Done when |
| --- | --- | --- |
| 1 | Mote home layout, the Hudson Valley and Catskills folder, the property schema and its check script | A hand-written property file passes the check |
| 2 | Crawl agent, extractor and verifier as calendar events | At least 36 houses pass every filter, a year of picks |
| 3 | Golden set, built as we go: every stay the user rates highly joins it | The crawl finds each golden stay without being told |
| 4 | Picks agent on a monthly schedule | The user would book at least one of the picks |
| 5 | Expo app with Picks, Property and Saved, plus push | Picks arrive on the phone and feedback lands in the state |
| 6 | Second region | A new folder and a crawl, with no code change |

## Open questions

- [ ] How do picks made in a calendar session reach the display of the user's own session?
- [ ] Reading availability often needs a browser that clicks through a date picker, which mote does not have. Add a Playwright script as a skill, or skip date checks in version 1?
- [ ] Which app store name is free on both iOS and Android?
- [ ] How does this make money once it has more than one user: subscription or host referrals?
