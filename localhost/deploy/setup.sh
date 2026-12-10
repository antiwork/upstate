#!/bin/sh
# Put all of Localhost on this one server: the agents, `mote serve`, the front and the web build, behind HTTPS.
#
#   sudo deploy/setup.sh <domain> [time zone] [site]   sudo deploy/setup.sh iocaihost.com America/New_York
#
# Run it on Ubuntu 24.04, from a clone of this repository, after the domain points at the server. It is safe to
# run again: after a `git pull` it builds again and restarts, and it never replaces a key that is already there.
# The site is the address people open, https://<domain> unless a proxy in front of the domain gives another one.
# Passkeys are bound to it. It is kept, so a later run without it keeps the site it had.
#
# What runs afterwards, each restarted by systemd when it stops:
#   localhost-agents   the sandbox container: one tick a minute, under the cost cap
#   localhost-serve    a second container: `mote serve` and the front, on 127.0.0.1:8080, with no key of the crawl
#   localhost-model    only for Claude on Amazon Bedrock: deploy/model-relay, which signs the agents' calls with
#                      the server's role, on the address of the host that the containers reach
#   caddy              HTTPS for the domain, with a certificate it gets itself, in front of the front
#
# The keys stay on this server, in files that only root reads:
#   sandbox/.env                 ANTHROPIC_API_KEY, SEARCH_API_KEY, GOOGLE_PLACES_KEY: you fill these in. For Claude
#                                on Amazon Bedrock, leave ANTHROPIC_API_KEY empty and set BEDROCK_REGION=us-east-2
#   /etc/localhost/serve.env     MOTE_KEY, made here. For accounts to connect their Google Calendar, add GOOGLE_CLIENT_ID and
#                                GOOGLE_CLIENT_SECRET of an OAuth client whose redirect address is <site>/v1/calendar/callback
#   /etc/localhost/agents.env    the cost cap of one tick, and the time zone of the calendar
#   /etc/localhost/model.env     with Bedrock, the token and the address of localhost-model for the agents, made here
# The accounts are in /var/lib/localhost/accounts.sqlite3, which only the owner of the repository reads: each with
# its password, hashed with scrypt, its passkeys, and its sessions and agent tokens, kept as their SHA-256.
set -eu

[ "$(id -u)" = 0 ] || { echo "run it with sudo" >&2; exit 1; }
DOMAIN="${1:?usage: sudo deploy/setup.sh <domain> [time zone] [site]}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
ZONE="${2:-$(cat /etc/timezone 2>/dev/null || echo UTC)}"
SITE="${3:-$(cat /etc/localhost/site 2>/dev/null || echo "https://$DOMAIN")}"
case "$SITE" in http://*|https://*) HOSTPORT="${SITE#*://}" ;; *) HOSTPORT="" ;; esac
case "$HOSTPORT" in ""|*[!A-Za-z0-9.:-]*) echo "the site is an address like https://example.com, with no path: $SITE" >&2; exit 1 ;; esac
OWNER="$(stat -c '%u:%g' "$REPO")"
[ "${OWNER%%:*}" != 0 ] || { echo "the repository belongs to root: clone it as an ordinary user, so the agents do not run as root" >&2; exit 1; }
[ -e "/usr/share/zoneinfo/$ZONE" ] || { echo "no such time zone: $ZONE" >&2; exit 1; }
cd "$REPO"
# Claude on Amazon Bedrock, with the server's role, when sandbox/.env names a region and holds no Anthropic key.
BEDROCK=""
if [ -e sandbox/.env ] && ! grep -Eq '^ANTHROPIC_API_KEY=.' sandbox/.env; then
  BEDROCK="$(sed -n 's/^BEDROCK_REGION=//p' sandbox/.env | tail -1)"
fi
case "$BEDROCK" in *[!a-z0-9-]*) echo "BEDROCK_REGION in sandbox/.env is not the name of a region: $BEDROCK" >&2; exit 1 ;; esac

echo "1/6 packages"
# Only what is missing: a machine that has Docker from another source keeps the one it has.
PACKAGES=""
command -v docker >/dev/null || PACKAGES="$PACKAGES docker.io"
command -v caddy >/dev/null || PACKAGES="$PACKAGES caddy"
command -v openssl >/dev/null || PACKAGES="$PACKAGES openssl"
[ -z "$BEDROCK" ] || python3 -c 'import botocore' 2>/dev/null || PACKAGES="$PACKAGES python3-botocore"
if [ -n "$PACKAGES" ]; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  # shellcheck disable=SC2086  # a list of package names, meant to be split
  apt-get install -y -qq $PACKAGES >/dev/null
fi
systemctl enable --now docker >/dev/null 2>&1 || true

echo "2/6 keys"
install -d -m 700 /etc/localhost
[ -s /etc/localhost/serve.env ] || printf 'MOTE_KEY=%s\n' "$(openssl rand -hex 24)" > /etc/localhost/serve.env
# From before the accounts: the one key of the phone app, and the one password of the site.
sed -i '/^APP_KEY=/d' /etc/localhost/serve.env
rm -f /etc/localhost/site-password
printf '%s\n' "$SITE" > /etc/localhost/site
install -d -m 700 -o "${OWNER%%:*}" -g "${OWNER##*:}" /var/lib/localhost
[ -s /etc/localhost/agents.env ] || printf 'LOCALHOST_COST_CAP=2.00\n' > /etc/localhost/agents.env
sed -i '/^TZ=/d' /etc/localhost/agents.env
printf 'TZ=%s\n' "$ZONE" >> /etc/localhost/agents.env
[ -e sandbox/.env ] || printf 'ANTHROPIC_API_KEY=\nSEARCH_API_KEY=\nGOOGLE_PLACES_KEY=\nBEDROCK_REGION=\n' > sandbox/.env
chown root:root sandbox/.env
chmod 600 sandbox/.env /etc/localhost/serve.env /etc/localhost/agents.env
# The agents pick for the user a region file names. An account sees those picks once it is linked to that user.
USER_NAME="$(sed -n 's/^user:[[:space:]]*//p' home/regions/*/region.md | head -1)"

echo "3/6 the image of the agents"
docker build -q -t localhost-agents sandbox >/dev/null

echo "4/6 the web build"
# It holds no key and names no user: people sign in, and the front gives each account its own state.
docker run --rm --user "$OWNER" -e HOME=/tmp -e CI=1 -e EXPO_NO_TELEMETRY=1 -e EXPO_PUBLIC_API_URL= \
  -v "$REPO/app":/app -w /app node:22-slim \
  sh -c 'npm ci --silent --no-audit --no-fund && npx expo export --platform web >/dev/null'
install -d -o "${OWNER%%:*}" -g "${OWNER##*:}" home/sessions home/logs home/requests home/proposals

echo "5/6 services"
cat > /etc/systemd/system/localhost-agents.service <<UNIT
[Unit]
Description=Localhost agents, in their sandbox
After=docker.service network-online.target localhost-model.service
Wants=network-online.target
Requires=docker.service

[Service]
EnvironmentFile=/etc/localhost/agents.env
ExecStartPre=-/usr/bin/docker stop localhost-agents
ExecStart=$REPO/sandbox/run
ExecStop=/usr/bin/docker stop localhost-agents
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
UNIT
# The server of the app can read the repository and write only the sessions, where the state is, the accounts, the
# proposals, an address a person adds in the app before the crawl takes it, and what MCP at /mcp writes: a booking
# request, and the log line of the push that tells the person about it.
cat > /etc/systemd/system/localhost-serve.service <<UNIT
[Unit]
Description=Localhost: mote serve and the front of the app
After=docker.service
Requires=docker.service

[Service]
ExecStartPre=-/usr/bin/docker stop localhost-serve
ExecStart=/usr/bin/docker run --rm --name localhost-serve --env-file /etc/localhost/serve.env \\
  -e FRONT_HOST=0.0.0.0 -e SITE=$SITE -e ACCOUNTS=/data/accounts.sqlite3 --user $OWNER -p 127.0.0.1:8080:8080 \\
  --cap-drop ALL --security-opt no-new-privileges \\
  -v $REPO:/repo:ro -v $REPO/home/sessions:/repo/home/sessions -v $REPO/home/requests:/repo/home/requests \\
  -v $REPO/home/logs:/repo/home/logs -v $REPO/home/proposals:/repo/home/proposals \\
  -v /var/lib/localhost:/data \\
  localhost-agents sandbox/serve 8080
ExecStop=/usr/bin/docker stop localhost-serve
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
if [ -n "$BEDROCK" ]; then
  # The relay runs on the host, where the role is, and listens on Docker's bridge, which only the containers reach.
  # The agents get its token and address from model.env: sandbox/run passes it to their container after sandbox/.env.
  GATEWAY="$(docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}')"
  [ -n "$GATEWAY" ] || { echo "Docker's bridge network has no gateway address" >&2; exit 1; }
  install -m 755 deploy/model-relay /usr/local/bin/localhost-model-relay
  TOKEN=""
  [ ! -s /etc/localhost/model.env ] || TOKEN="$(sed -n 's/^ANTHROPIC_API_KEY=//p' /etc/localhost/model.env)"
  printf 'ANTHROPIC_API_KEY=%s\nANTHROPIC_BASE_URL=http://%s:8790\n' "${TOKEN:-$(openssl rand -hex 24)}" "$GATEWAY" > /etc/localhost/model.env
  chmod 600 /etc/localhost/model.env
  cat > /etc/systemd/system/localhost-model.service <<UNIT
[Unit]
Description=Localhost: the agents' model, Claude on Amazon Bedrock with the server's role
After=docker.service network-online.target
Wants=network-online.target
Requires=docker.service

[Service]
EnvironmentFile=/etc/localhost/model.env
Environment=BEDROCK_REGION=$BEDROCK
ExecStart=/usr/local/bin/localhost-model-relay
DynamicUser=yes
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
else
  systemctl disable -q --now localhost-model 2>/dev/null || true
  rm -f /etc/systemd/system/localhost-model.service /etc/localhost/model.env /usr/local/bin/localhost-model-relay
fi

echo "6/6 HTTPS"
# Anyone may load the site, and must sign in to see anything: bin/front gives each account its own picks and what it
# chose, and nothing of what the agents do.
cat > /etc/caddy/Caddyfile <<CADDY
$DOMAIN {
	encode gzip
	reverse_proxy 127.0.0.1:8080
}
CADDY
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1 || {
  echo "the Caddyfile is not valid: caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile" >&2
  exit 1
}
systemctl daemon-reload
systemctl enable -q localhost-serve localhost-agents caddy
systemctl restart localhost-serve caddy
MODEL="Claude, with ANTHROPIC_API_KEY in sandbox/.env"
if [ -n "$BEDROCK" ]; then
  systemctl enable -q localhost-model
  systemctl restart localhost-model
  MODEL="Claude on Amazon Bedrock in $BEDROCK, through localhost-model with the server's role"
fi

# The agents start once each key they need is there. With Bedrock, the Anthropic key is not one of them.
NEEDED="SEARCH_API_KEY|GOOGLE_PLACES_KEY"
[ -n "$BEDROCK" ] || NEEDED="ANTHROPIC_API_KEY|$NEEDED"
MISSING="$(grep -Eo "^($NEEDED)=\$" sandbox/.env | tr -d = | paste -sd, - | sed 's/,/, /g')"
if [ -n "$MISSING" ]; then
  systemctl stop localhost-agents 2>/dev/null || true
  AGENTS="not started: put $MISSING in $REPO/sandbox/.env (sudo nano), then run this again"
else
  systemctl restart localhost-agents
  AGENTS="running: one tick a minute, at most \$$(sed -n 's/^LOCALHOST_COST_CAP=//p' /etc/localhost/agents.env) a tick, calendar in $ZONE"
fi

cat <<DONE

Localhost is on $SITE
  the site             signed out, what Localhost is and its waitlist; an account takes an invite, then adds a passkey
  the waitlist         sudo docker exec localhost-serve bin/accounts waitlist
  the invites          a link for one account, good for 14 days, to send by hand; the account sees that user's picks:
                       sudo docker exec localhost-serve bin/accounts invite ${USER_NAME:-<the user of a region file>}
  the agents           $AGENTS
  the model            $MODEL
  the accounts         sudo docker exec localhost-serve bin/accounts list, and link <email> <user> to give one other picks
  the phone app        EXPO_PUBLIC_API_URL=$SITE
  your own agents      MCP at $SITE/mcp, with a token that the account makes in the app, under Account
  what happened        journalctl -u localhost-agents -f, and $REPO/home/logs/runs.jsonl
  crawl now            sudo docker exec -e LOCALHOST_EVENT=crawl localhost-agents home/skills/localhost/crawl.py
DONE
