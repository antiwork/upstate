"""Postgres: the one place a property, a run's cost and a month's picks are written.

The crawl is resumable because the queue is a table: a row is `new`, then `claimed` for the length
of one agent turn, then `done` or `rejected`. A claim older than CLAIM_TTL is taken back, so a
killed container loses at most one batch.
"""
import json
import os

import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.environ.get("DATABASE_URL", "postgres://upstate:upstate@127.0.0.1:5433/upstate")
CLAIM_TTL_MINUTES = int(os.environ.get("CLAIM_TTL_MINUTES", "25"))

SCHEMA = """
create table if not exists properties (
  id            bigserial primary key,
  key           text unique not null,
  name          text not null,
  url           text,
  booking_url   text,
  contact       text,
  town          text,
  county        text,
  region        text,
  lat           double precision,
  lon           double precision,
  kind          text,
  booking_platform text,
  direct_booking   boolean,
  price_min     int,
  price_max     int,
  sleeps        int,
  bedrooms      int,
  amenities     text[] not null default '{}',
  photos        jsonb not null default '[]',
  floor_plan    text,
  floor_plan_possible boolean not null default false,
  site_map      text,
  summary       text,
  why_good      text,
  season_note   text,
  evidence      jsonb not null default '{}',
  source        text not null default 'osm',
  status        text not null default 'new',
  reject_reason text,
  attempts      int not null default 0,
  claimed_at    timestamptz,
  checked_at    timestamptz,
  extract_model text,
  created_at    timestamptz not null default now()
);
create index if not exists properties_status on properties (status);
create index if not exists properties_region on properties (region, status);
create index if not exists properties_town on properties (town);

create table if not exists agent_runs (
  id          bigserial primary key,
  kind        text not null,
  model       text,
  items       int not null default 0,
  stored      int not null default 0,
  rejected    int not null default 0,
  tokens_in   bigint not null default 0,
  tokens_out  bigint not null default 0,
  tokens_read bigint not null default 0,
  tokens_write bigint not null default 0,
  usd         numeric(12,4) not null default 0,
  status      text not null default 'running',
  note        text,
  session     text,
  started_at  timestamptz not null default now(),
  ended_at    timestamptz
);

create table if not exists users (
  id          bigserial primary key,
  name        text not null,
  email       text,
  home_base   text not null,
  drive_hours int not null default 3,
  budget_max  int not null default 500,
  party       text,
  likes       text[] not null default '{}',
  dislikes    text[] not null default '{}',
  past_stays  text[] not null default '{}',
  notes       text,
  created_at  timestamptz not null default now()
);

create table if not exists picks (
  id          bigserial primary key,
  user_id     bigint not null references users(id) on delete cascade,
  month       text not null,
  model       text,
  note        text,
  usd         numeric(12,4) not null default 0,
  created_at  timestamptz not null default now(),
  unique (user_id, month)
);

create table if not exists pick_items (
  id          bigserial primary key,
  pick_id     bigint not null references picks(id) on delete cascade,
  property_id bigint not null references properties(id),
  rank        int not null,
  why         text not null,
  watch       text
);

-- Upstate does not book. A request is a row here; the email to the person whose shortlist it is
-- is what actually starts the booking, and their own agents carry it from there.
create table if not exists booking_requests (
  id          bigserial primary key,
  user_id     bigint not null references users(id) on delete cascade,
  property_id bigint not null references properties(id),
  check_in    date not null,
  check_out   date not null,
  party       int not null default 2,
  note        text,
  status      text not null default 'pending',
  error       text,
  created_at  timestamptz not null default now(),
  sent_at     timestamptz,
  unique (user_id, property_id, check_in, check_out)
);
create index if not exists booking_requests_status on booking_requests (status);
"""


def connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, autocommit=True)


MIGRATIONS = (
    "alter table properties add column if not exists photos jsonb not null default '[]'",
    "alter table properties add column if not exists floor_plan text",
    "alter table properties add column if not exists floor_plan_possible boolean not null default false",
    "alter table properties add column if not exists site_map text",
)


def init():
    with connect() as conn:
        conn.execute(SCHEMA)
        for statement in MIGRATIONS:
            conn.execute(statement)  # psycopg3 sends one statement per execute, so they go one by one
    return DATABASE_URL


def save_photos(property_id, photos, floor_plan=None, possible=False, site_map=None):
    """The photos mirrored for one property, the floor plan if the page named one, and whether the page
    merely mentioned a floor plan (so nobody has to guess later which of the two happened)."""
    from psycopg.types.json import Jsonb

    with connect() as conn:
        row = conn.execute(
            "update properties set photos = %s, floor_plan = %s, floor_plan_possible = %s, site_map = %s "
            "where id = %s returning id",
            (Jsonb(list(photos or [])), floor_plan, bool(possible), site_map, property_id)).fetchone()
    if not row:
        raise LookupError(f"no property {property_id}")
    return row["id"]


def needing_photos(region=None, limit=200):
    """Stored properties with a URL and no photo yet, oldest first, so a backfill can be resumed."""
    sql = """select id, key, name, url from properties
             where status = 'done' and coalesce(url, '') <> ''
               and coalesce(jsonb_array_length(photos), 0) = 0"""
    params = {"limit": limit}
    if region:
        sql += " and region = %(region)s"
        params["region"] = region
    sql += " order by id limit %(limit)s"
    with connect() as conn:
        return conn.execute(sql, params).fetchall()


def photo_stats(region=None):
    """How many stored properties have photos, a floor plan, or only a mention of one."""
    sql = """select count(*) as total,
                    count(*) filter (where jsonb_array_length(photos) > 0) as with_photos,
                    count(*) filter (where floor_plan is not null) as with_floor_plan,
                    coalesce(sum(jsonb_array_length(photos)), 0) as photos_total
             from properties where status = 'done'"""
    params = {}
    if region:
        sql += " and region = %(region)s"
        params["region"] = region
    with connect() as conn:
        return dict(conn.execute(sql, params).fetchone())


def domain(url):
    """The same stay is often two OSM nodes: one home, one restaurant. The site is the identity."""
    if not url:
        return None
    host = url.split("//")[-1].split("/")[0].lower()
    return host[4:] if host.startswith("www.") else host


def add_candidates(rows):
    """Insert candidates from OSM or the curated list, one row per site. Returns how many were new."""
    if not rows:
        return 0
    with connect() as conn:
        seen = {domain(r["url"]) for r in conn.execute("select url from properties").fetchall() if r["url"]}
        seen.discard(None)
    kept = []
    for row in rows:
        d = domain(row.get("url"))
        if d and d in seen:
            continue
        if d:
            seen.add(d)
        kept.append(row)
    rows = kept
    sql = """
    insert into properties (key, name, url, town, county, region, lat, lon, kind, source)
    values (%(key)s, %(name)s, %(url)s, %(town)s, %(county)s, %(region)s, %(lat)s, %(lon)s, %(kind)s, %(source)s)
    on conflict (key) do update set
      url = coalesce(excluded.url, properties.url),
      town = coalesce(properties.town, excluded.town),
      county = coalesce(properties.county, excluded.county),
      region = coalesce(properties.region, excluded.region)
    returning (xmax = 0) as inserted
    """
    fresh = 0
    with connect() as conn, conn.cursor() as cur:
        for row in rows:
            row.setdefault("source", "osm")
            cur.execute(sql, row)
            fresh += sum(1 for r in cur.fetchall() if r["inserted"])
    return fresh


def claim(limit, region=None):
    """Take up to `limit` rows for one turn: stale claims come back first, then new, then retries."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""
        update properties set status = 'new', claimed_at = null
        where status = 'claimed' and claimed_at < now() - make_interval(mins => %s)
        """, (CLAIM_TTL_MINUTES,))
        cur.execute("""
        update properties p set status = 'claimed', claimed_at = now(), attempts = attempts + 1
        where p.id in (
          select id from properties
          where (status = 'new' and url is not null and (%(region)s::text is null or region = %(region)s::text))
             or (status = 'failed' and attempts < 3 and url is not null and (%(region)s::text is null or region = %(region)s::text))
          order by (source = 'curated') desc, id
          limit %(limit)s
          for update skip locked
        )
        returning id, name, url, town, kind, attempts
        """, {"limit": limit, "region": region})
        return cur.fetchall()


def release(ids, why="the turn ended before this candidate was stored"):
    """Give claimed rows back to the queue, so a killed or short turn costs nothing but its tokens."""
    if not ids:
        return 0
    with connect() as conn:
        cur = conn.execute("""
        update properties set status = case when attempts >= 3 then 'failed' else 'new' end,
               reject_reason = coalesce(reject_reason, %s), claimed_at = null
        where id = any(%s) and status = 'claimed'
        """, (why, list(ids)))
        return cur.rowcount


def pending(region=None):
    with connect() as conn:
        row = conn.execute("""
        select count(*) filter (where status = 'new') as new,
               count(*) filter (where status = 'claimed') as claimed,
               count(*) filter (where status = 'done') as done,
               count(*) filter (where status = 'rejected') as rejected,
               count(*) filter (where status = 'failed') as failed,
               count(*) as total
        from properties where (%s::text is null or region = %s::text)
        """, (region, region)).fetchone()
    return row


def get_property(pid):
    with connect() as conn:
        return conn.execute("select * from properties where id = %s", (pid,)).fetchone()


def start_run(kind, model, items, note=None):
    with connect() as conn:
        return conn.execute(
            "insert into agent_runs (kind, model, items, note) values (%s, %s, %s, %s) returning id",
            (kind, model, items, note)).fetchone()["id"]


def end_run(run_id, status, tokens=None, usd=0, stored=0, rejected=0, session=None, note=None):
    t = tokens or {}
    with connect() as conn:
        conn.execute("""
        update agent_runs set status = %s, tokens_in = %s, tokens_read = %s, tokens_write = %s, tokens_out = %s,
               usd = %s, stored = %s, rejected = %s, session = %s, note = coalesce(%s, note), ended_at = now()
        where id = %s
        """, (status, t.get("in", 0), t.get("read", 0), t.get("write", 0), t.get("out", 0),
              usd, stored, rejected, session, note, run_id))


def spent(kind=None):
    with connect() as conn:
        row = conn.execute("select coalesce(sum(usd), 0) as usd from agent_runs where (%s::text is null or kind = %s::text)",
                           (kind, kind)).fetchone()
    return float(row["usd"])


def save_picks(user_id, month, model, note, picks, usd=0.0):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""
        insert into picks (user_id, month, model, note, usd) values (%s, %s, %s, %s, %s)
        on conflict (user_id, month) do update set model = excluded.model, note = excluded.note,
          usd = excluded.usd, created_at = now()
        returning id
        """, (user_id, month, model, note, usd))
        pick_id = cur.fetchone()["id"]
        cur.execute("delete from pick_items where pick_id = %s", (pick_id,))
        for rank, p in enumerate(picks, 1):
            cur.execute("insert into pick_items (pick_id, property_id, rank, why, watch) values (%s,%s,%s,%s,%s)",
                        (pick_id, p["property_id"], rank, p["why"], p.get("watch") or None))
    return pick_id


def latest_picks(user_id):
    with connect() as conn:
        pick = conn.execute("select * from picks where user_id = %s order by created_at desc limit 1",
                            (user_id,)).fetchone()
        if not pick:
            return None, []
        items = conn.execute("""
        select i.rank, i.why, i.watch, p.* from pick_items i join properties p on p.id = i.property_id
        where i.pick_id = %s order by i.rank
        """, (pick["id"],)).fetchall()
    return pick, items


def jsonb(value):
    return json.dumps(value)
