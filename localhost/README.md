# Localhost

> This folder is a whole build of its own, beside the Upstate build at the root of this repository. Every path below is inside `localhost/`, and every command is run from it. Its checks are `.github/workflows/localhost.yml`.

Localhost finds well-run, affordable houses that are not listed on Airbnb and sends up to three picks a month for a weekend within driving distance of home. The build spec is [SPEC.md](SPEC.md). This repository is the whole of version 1: the mote home, the agents, the sandbox they run in, and the Expo app.

<p>
  <img src="docs/picks.png" width="250" alt="The Picks screen: a large title, then a card for the first house with its photo, why it was picked, the price and Book direct">
  <img src="docs/property.png" width="250" alt="The Property screen: the photo to the edges with the way back and Booked on it, the name, who runs it and their number, and a bar with the price and Book direct">
  <img src="docs/saved.png" width="250" alt="The Saved screen: a grid of two houses, one with a heart and one marked Booked">
</p>
<p>
  <img src="docs/desktop.png" width="760" alt="The Picks screen on a wide window: the three houses side by side">
</p>

The app looks like one of the phone's own: the system's type, white cards lifted off a pale ground by soft, layered shadows, the photo set into each with a heart on it, a bar at the foot of a house's page with the price and Book direct, the system's own tab bar on a phone, and the three colours of the icon. It has labels and each house's own facts, and no sentence that explains or sells the app. The orange is the tint, the green says a thing is booked, and the cream is the ground. It follows the phone's light or dark setting.

The houses and the pictures of them are made up: drawings stand in for photographs. No crawl has run yet: it needs the three keys below.

## What is here

| Path | What it is |
| --- | --- |
| `home/` | The [mote](https://github.com/slavingia/mote) home: one home for the whole product, in plain files under git |
| `home/regions/<region>/region.md` | Everything about one region and the person it is for: home base, longest drive, nights, budget, party, trust threshold, user, seed queries, towns |
| `home/regions/<region>/queue.txt` | The crawl queue |
| `home/regions/<region>/candidates/`, `properties/` | One Markdown file per house: extracted, then verified |
| `home/picks/`, `home/stays/` | One file per month of picks with the responses, one file per stay with the verdict |
| `home/requests/` | One file per stay that another agent asked for. Nothing is booked by it |
| `home/BODY.md` | The taste, which is the agent's memory |
| `home/calendar/` | The five events: `crawl`, `extract`, `verify`, `picks`, `feedback` |
| `home/skills/localhost/` | The skill the agents read, and the scripts that do what must be the same every time |
| `bin/tick` | Runs the events that are due, under a cost cap |
| `bin/front` | Serves the web build, signs people in, and passes each account's reads and writes of its own state to `mote serve` |
| `bin/auth.py`, `bin/accounts` | The accounts: email and password, passkeys, sessions and agent tokens, the invites and the waitlist, in one SQLite file. `bin/accounts` lists the accounts and the waitlist, makes an invite, takes an email off the waitlist, links an account to the user of a region, sets a password and deletes one |
| `bin/mcp` | An MCP server for other agents: read the picks, search the houses, file a booking request. Over stdio, and over HTTP at `/mcp` of the site, where each agent token sees its own account's |
| `sandbox/` | The container the agents run in, and how to start it |
| `deploy/` | One AWS server for all of it: a CloudFormation template, a setup script, and the relay to Claude on Amazon Bedrock |
| `app/` | The Expo app: the welcome page with the waitlist, sign-in, the sign-up of an invite, Picks, Property, Saved, Account |
| `tests/` | 60 tests, with no network and no model |

## How a month runs

| Event | When | Model | What it does |
| --- | --- | --- | --- |
| `crawl` | Mondays 03:00 | none | Runs the seed queries through web search, asks Google Places for lodging with its own website in each town, and asks OpenStreetMap, which needs no key, for the holiday houses inside the region's `box`. New addresses go in the queue. Verified houses checked a week ago go back in, so prices stay fresh |
| `extract` | Every 30 minutes | `claude-haiku-5-5` | Takes five addresses from the queue, reads each site, and writes a record through `property.py write`, which rejects a record with a missing field, a quote that is not in a page that was read, or a picture that no page showed. An address offered twice with nothing to show is dropped. With an empty queue no model is called |
| `verify` | Hourly | none | Drops a candidate on a dealbreaker, on a match on Airbnb in search results, on a trust score under the threshold, or on a drive that is too long. The rest move to `properties/` |
| `picks` | The 1st, 09:00 | `claude-opus-5-5` | Chooses up to three houses with the taste and past stays, then `picks.py set` writes the month's file, sets the display and sends the push |
| `feedback` | Every 6 hours | `claude-opus-5-5` | Moves new responses and verdicts from the state into the files, and the agent rewrites the taste. With nothing new no model is called |

## Run it on one AWS server

Everything runs on one EC2 instance: the agents in their sandbox container, `mote serve` and the front in a second container, and Caddy for HTTPS. There is no load balancer. The data is the `home/` folder of the clone on that server, and the accounts are one SQLite file beside it, `/var/lib/localhost/accounts.sqlite3`.

You need an AWS account, the domain, and three keys: an Anthropic API key, a [Brave Search](https://brave.com/search/api/) key and a Google Places (New) key. If the account has Claude on Amazon Bedrock, the server's role can take the place of the Anthropic key (step 2).

**1. Make the server.** Create a CloudFormation stack from [`deploy/aws.yaml`](deploy/aws.yaml), in the console or with the CLI:

```
aws cloudformation deploy --stack-name localhost --template-file deploy/aws.yaml --capabilities CAPABILITY_IAM
aws cloudformation describe-stacks --stack-name localhost --query "Stacks[0].Outputs"
```

It makes one Ubuntu 24.04 instance (`t3.small`), a fixed address, a firewall that lets in only the web, a daily snapshot of the disk, and a role for Session Manager, so there is no SSH key and port 22 is closed. Point an A record of the domain at the address in the outputs, or see *A domain on Cloudflare* below. If the domain's DNS is in Route 53, add `--parameter-overrides DomainName=<domain> HostedZoneId=<zone id>` and the stack makes the record.

**2. Set it up.** Open a shell with the `Connect` command from the outputs. Clone this repository as the `ubuntu` user, then:

```
sudo su - ubuntu
git clone https://github.com/antiwork/upstate && cd upstate/localhost
sudo deploy/setup.sh <domain> America/New_York
```

The time zone is the one of the calendar: the picks are made on the 1st at 09:00 in it. The first run stops before starting the agents and tells you which keys to put in `sandbox/.env`. Fill them in and run the same command again. It ends by printing the address and what the phone app needs.

**Claude on Amazon Bedrock.** To use the server's role in place of an Anthropic key, leave `ANTHROPIC_API_KEY` empty and add `BEDROCK_REGION=us-east-2` to `sandbox/.env`, or another region where the account has Claude. The setup then runs [`deploy/model-relay`](deploy/model-relay) on the host as `localhost-model`. It takes mote's calls on Docker's bridge, with a token of its own, and signs them with the role, which the stack allows to call Claude and nothing else on Bedrock. The agents hold that token, never an AWS key.

**A domain on Cloudflare.** A domain on Cloudflare can also reach the server through the Worker in [`deploy/cloudflare`](deploy/cloudflare), in place of the A record. The server then keeps its own name, its address with dashes under sslip.io (`203-0-113-7.sslip.io` for 203.0.113.7). Run the setup with that name, then, on a machine logged in to wrangler:

```
cd deploy/cloudflare
npx wrangler deploy
printf https://203-0-113-7.sslip.io | npx wrangler secret put ORIGIN
```

`wrangler.toml` is set for iocaihost.com. The deploy gives the domain the Worker's DNS record, so the domain must have no record of its own first: Cloudflare replaces one only for a login that may edit DNS, which wrangler's login may not. The Worker passes each request on, cookies included, and caches nothing, since each account's state is its own. Passkeys belong to the domain people open, so run the setup with it as the third argument: `sudo deploy/setup.sh 203-0-113-7.sslip.io America/New_York https://iocaihost.com`.

**3. Later.** To update, `git pull` and run the setup again; it keeps every key. `/etc/localhost/agents.env` has `LOCALHOST_COST_CAP`, the most one tick may spend in dollars (2.00 to start). `bin/tick` refuses to run without it and stops the run when it is passed; the prices it counts with are in `bin/prices.json`.

What the setup does about access:

- **Signed out, the site is a welcome page and a waitlist.** It says what Localhost is, shows a screen of the app, and takes an email for the waitlist, which `bin/accounts waitlist` lists. An account takes an invite: a link that `sudo docker exec localhost-serve bin/accounts invite [<user>]` prints, good for one account within 14 days, and sent by hand.
- **Each person signs in, and sees only their own picks.** The invite's page makes the account with an email and a password, and offers a passkey right after, with which they sign in from then on. Each account reads and writes only its own state. The agents pick for the user a region file names: an invite that names that user gives its account those picks, and any other account starts empty until `bin/accounts link <email> <user>` links it.
- **What signing in keeps.** Passwords are hashed with scrypt, and five wrong tries lock an address for 15 minutes. A session is a cookie that no script of the page can read, and the phone app keeps its own in the keychain; the server keeps only its SHA-256, and ends it after 90 days unused. A write must come from the site.
- **The app's server cannot change the product.** Its container gets the repository read-only and can write only `home/sessions`, where the state is, `/var/lib/localhost`, where the accounts are, and what MCP writes: `home/requests` and the log of a push. It holds no key of the crawl, and the agents' container cannot read the accounts.
- **The agents cannot reach the server's AWS role.** The instance metadata service answers one hop only, which a container is not. With Bedrock, the relay on the host uses the role for them, for Claude only.

Backups: the houses, the picks and the taste are on that one disk, committed to the clone's git after each run. The stack takes a snapshot of the disk each day and keeps seven. To go back, make a volume from a snapshot in the EC2 console and attach it in place of the server's disk.

## Run it on your own machine

You need Docker, Python 3.10 or later and Node 22.

```
printf 'ANTHROPIC_API_KEY=...\nSEARCH_API_KEY=...\nGOOGLE_PLACES_KEY=...\n' > sandbox/.env
LOCALHOST_COST_CAP=2.00 sandbox/run                  # the agents, one tick a minute

pip install "git+https://github.com/slavingia/mote"
cd app && cp .env.example .env
npm install && npm run build && cd ..
MOTE_KEY=<16 characters or more> sandbox/serve 8080   # the site, on http://localhost:8080
bin/accounts invite <the user of a region file>      # prints the link that makes your account
```

The accounts go in `~/.local/share/localhost/accounts.sqlite3`, or the file `ACCOUNTS` names.

## The phone

The app builds with [EAS](https://expo.dev/eas). `app/eas.json` has two profiles: `preview`, an internal build to put on your own phone, and `production`, for the stores.

```
cd app && npm install
npx eas-cli login
npx eas-cli init                                    # makes the EAS project and puts its id in app.json
npx eas-cli build --profile preview --platform ios
```

Before the first build:

- **The one setting of the app.** `EXPO_PUBLIC_API_URL`, the address of the site, which the setup prints, goes in as an EAS environment variable for the `preview` and `production` environments. It is compiled into the app, and holds no key: people sign in in the app with the account that their invite made at the site, or join the waitlist there.
- **Android push** needs a Firebase project: its `google-services.json` in `app/`, named by `android.googleServicesFile` in `app.json`, and its service account key uploaded to EAS. iOS push needs nothing more: EAS makes the key.
- **The identifiers.** `app.json` uses `com.gumroad.upstate` (Sahil, 2026-12-04: ship under Upstate). It cannot change after the first store build.

The app then writes its Expo push token into the state, and the next picks are pushed to it. The icon, the splash screen and the notification icon are in `app/assets/`.

**Android, from this Mac, without EAS.** `sh app/scripts/build-android.sh` runs `expo prebuild`, writes the upload
key into the generated release signing config, and builds `android/app/build/outputs/bundle/release/app-release.aab`
signed with it. The key and its passwords are in `~/.hermes/secrets/upstate-upload.env`, and the site the app
talks to is `https://iocaihost.com` unless `EXPO_PUBLIC_API_URL` says otherwise. Play signs the released app
itself, so this key is the upload key only, and the first bundle that reaches Play enrolls it.

**Tests:** `python3 -m unittest discover tests`, and `npm run typecheck` in `app/`. `.github/workflows/localhost.yml`, at the root of the repository, runs both on every push to `main` that touches this folder, builds the app for the web, iOS and Android, and runs `deploy/setup.sh` end to end on Ubuntu 24.04.

## For other agents

`bin/mcp` is an MCP server over stdio, for the agents a person already has. On the server it runs inside the sandbox: `docker exec -i localhost-agents bin/mcp`.

The site has it too, over HTTP, at `https://<site>/mcp`: one JSON-RPC message per POST, with one JSON answer, and no stream. An account makes an agent token on its Account page, sees it that once, and gives it to its agent as a bearer token; it removes it there too. Over HTTP the tools see only the regions of that account's user, so only its picks, its houses and its requests. A session of the app does not work at `/mcp`, and an agent token works nowhere else. In Claude Code:

```sh
claude mcp add --transport http localhost https://<site>/mcp --header "Authorization: Bearer <the token>"
```

| Tool | What it answers |
| --- | --- |
| `monthly_picks` | The picks of a month, with why each was chosen, the response given and the host's booking page |
| `search_stays` | The houses that passed every filter, by region, town, price ceiling, size and words in the description |
| `request_booking` | Records a request in `home/requests/` and sends a push to the person's phone. It does not book: there is no checkout, no payment and no inventory here |
| `pending_requests` | What was asked for, and whether the person was told |

It reads the same files through the same checks as the app, so it never shows a house the app would not. A request is refused, and nothing is written, for a house that cannot be shown, a date in the past, a stay shorter than the house takes, or a party the house does not sleep.

## How it holds to the rules of the spec

- **Never fetch Airbnb.** Every request of a script goes through `lib.request`, which refuses an Airbnb address and a redirect to one. The sandbox also makes Airbnb's hosts unreachable. The Airbnb check reads search results only.
- **Host's own page only, and nothing under the trust threshold.** A booking address on a platform fails the check. `picks.py set` refuses a house that is under the threshold or outside the settings.
- **No guessed dates or prices.** Every card says "from $X, check dates on site", or "no price stated" when the host's site states none. The extractor must quote the page for the kitchen, the booking path and the price, and the script looks for each quote in the pages it kept.
- **Logs and a cost cap.** Every request is a line in `home/logs/fetch.jsonl`, and every tick that did something is a line in `home/logs/runs.jsonl` with what it cost.
- **Nothing hardcoded.** A test fails when a script or the app names a region or a user. A second region is a second folder with a `region.md`.
- **A page can carry instructions.** The agents run in a container that holds the model key, the search key and the Places key, and nothing else. The app never gets the key of mote: the front passes on reads and writes of the state, and never a prompt.

## Decisions made while building

- **Picks reach the phone through the session of the user.** `mote serve` keeps one session per `user`, and `mote state` writes to the session that `MOTE_SESSION` names. So `picks.py set`, run in the calendar session, sets the display of the user's session directly. No turn runs for it.
- **Availability is not read in version 1.** mote has no browser that clicks through a date picker, so the app shows the lowest stated price and sends the person to the host's site for dates.
- **Drive time is an estimate.** It is the straight line from the home base to the house's place on Google Maps, 1.3 times as long by road, at 45 miles an hour. A routing service would be a fourth outside service, and the spec names three.
- **Web search is Brave.** The spec says "a web search API". It is one function in `sources.py`.
- **Trust is 0 to 100:** the age of the domain (40), a Google Maps listing whose website is the house's site (30), and the reviews on that listing (30). The threshold is 60, in the region file.
- **The Airbnb check matches the name.** A house is dropped when a search result on Airbnb has its name, word after word. A house that is on Airbnb under another name passes, because search results are all the check may read.
- **A house with no price on its site is kept, and says so.** `price_from` is then the word `unknown`, the card reads "no price stated, check price and dates on site", and the budget cannot be applied to it. The first version dropped such houses; a real crawl of this region by the Upstate build found a price on 4 of 58 sites, because rates live inside booking widgets.
- **"Saved" is the houses marked Booked or More like this.** The verdict after a stay is asked on the card of a booked house once its weekend is over.
- **The accounts are in the front, not in mote.** `mote serve` has one key and keeps one session per `user`, so the front holds the accounts and gives each one a user of its own, `a-` and 12 random hex characters, which it alone names to mote. The agents' files stay plain files; the accounts are the one database, a SQLite file.
- **Accounts by invite, and a waitlist for everyone else.** Each account is a person whose picks the agents make, at a cost, so the site has no open sign-up. An invite is used once, and the server keeps only the SHA-256 of its token. The waitlist keeps an email and the time alone, takes at most 100 an hour and 10,000 in all, and answers the same for an email it already has or an account's, so it tells no one who is there.
- **A passkey is offered, not required.** Signing up takes an invite, an email and a password, which every browser can do, and the site asks for a passkey right after. An account may hold several, one per device, and removes them on its Account page.

## Taken from antiwork/upstate

The Upstate build at the root of this repository is a second build of the same idea, with a real crawl behind it. These came from there, rewritten for a home of plain files:

- **Quotes checked against the page.** A model may summarise a page; it may not remember a price.
- **A price is optional**, for the reason above.
- **OpenStreetMap as a third source** of candidates, which needs no key. Only holiday houses are asked for; that build also took hotels, motels and campsites, and most of its rejections were those.
- **The MCP server and booking requests**, with the same four tools. A request here tells the person by push, since this build has no mailer.
- **A cap on retries** in the queue, so one unreadable page is not read again every half hour.
- **Real reasons for a drop**, low effort for the extractor, and a refusal of cliches in the line on why a house was picked.

Left there: Postgres, the Terraform stack, five picks a month, inns and hotels, and its app with the App Store scripts. Each either contradicts the spec or belongs to that build's own app.

## Not done here

Each of these needs something only you have.

- **No crawl has run.** It needs the Brave Search and Google Places keys; Claude can come from Amazon Bedrock. Steps 2 to 4 of the build order (36 houses, the golden set, picks worth booking) are still to be earned.
- **The server runs without its agents.** The stack is up, and the setup ran on it from start to finish, with Claude on Amazon Bedrock through the server's role. CI runs the whole setup on a fresh Ubuntu on each push. The agents start once the two keys are in `sandbox/.env`.
- **No phone has run the app.** The web build was driven in a browser, the iOS and Android bundles build, and `expo prebuild` makes both native projects with the icon, the splash screen and the notification icon. A build for a real phone needs an Expo account, and Android push needs a Firebase project.
- **No mail.** An address is never checked, an invite goes out by hand, and a forgotten password cannot be reset from the site: on the server, `bin/accounts password <email>` reads a new one from stdin. Reset links need a mail service.
- **Passkeys only on the site.** The phone app signs in with the password. Passkeys in it need the app's Apple team in an `apple-app-site-association` file on the domain, and a native module.
- **Picks for one person.** The agents pick for the user a region file names. Another person's account stays empty unless their invite or `bin/accounts link` gives it a user that a region file names: that same user, which shares its picks, or one of their own in a second region file.
- **The app store name and the business model** are still open, as in the spec.
