"""The page a person opens. Standard library only: `python -m upstate.web 8080`.

Server-rendered from Postgres, no build step, no framework. `/u/<id>` is the month's picks,
`/api/picks?user=<id>` is the same thing as JSON for the app that comes later.
"""
import argparse
import html
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import db, photos

PHOTO_DIR = Path(os.environ.get("UPSTATE_CACHE", Path(__file__).resolve().parent.parent / "cache")) / "photos"
PUBLIC_BASE = os.environ.get("UPSTATE_PUBLIC_BASE", "").rstrip("/")
PHOTO_NAME = re.compile(r"^[0-9a-f]{16}\.(jpg|png|webp|avif)$")
TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "avif": "image/avif"}

CSS = """
:root{--ink:#14140f;--paper:#faf8f4;--muted:#6d6a5f;--line:#e2ddd2;--accent:#2f4a3a}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.55 ui-serif,Georgia,'Times New Roman',serif}
header{padding:38px 28px 8px;max-width:980px;margin:0 auto}
header .kicker{font:600 12px/1 ui-sans-serif,system-ui;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
h1{font-size:44px;line-height:1.05;margin:14px 0 6px;letter-spacing:-.02em}
h1 em{font-style:normal;color:var(--accent)}
.lede{color:var(--muted);max-width:60ch;margin:0 0 4px}
main{max-width:980px;margin:0 auto;padding:18px 28px 80px}
.card{display:grid;grid-template-columns:1fr;gap:6px;padding:26px 0;border-top:1px solid var(--line)}
.hero{width:100%;max-height:340px;object-fit:cover;border-radius:12px;display:block;margin:0 0 14px;background:#ece7dc}
.thumbs{display:flex;gap:6px;flex-wrap:wrap;margin:12px 0 0}
.thumbs img{width:92px;height:68px;object-fit:cover;border-radius:8px;display:block}
.thumbs figure{margin:0;position:relative}
.thumbs figcaption{font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-top:3px}
.plan{outline:2px solid var(--accent)}
.card h2{font-size:25px;margin:0;letter-spacing:-.01em}
.meta{font:13px/1.4 ui-sans-serif,system-ui;letter-spacing:.03em;color:var(--muted);text-transform:uppercase}
.why{margin:8px 0 0;font-size:18px}
.watch{margin:8px 0 0;font:14px/1.5 ui-sans-serif,system-ui;color:var(--muted)}
.watch b{color:var(--ink);font-weight:600}
.book{display:inline-block;margin-top:12px;font:600 14px/1 ui-sans-serif,system-ui;color:var(--accent);
      text-decoration:none;border-bottom:1px solid var(--accent);padding-bottom:3px}
.rank{font:600 12px/1 ui-sans-serif,system-ui;color:var(--muted)}
footer{max-width:980px;margin:0 auto;padding:0 28px 60px;font:13px/1.6 ui-sans-serif,system-ui;color:var(--muted)}
.grid{display:grid;gap:14px}
a.user{color:var(--ink)}
.empty{padding:40px 0;color:var(--muted)}
@media(min-width:760px){.card{grid-template-columns:56px 1fr}h1{font-size:56px}}
"""


def page(title, body):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><style>{CSS}</style></head><body>{body}</body></html>"""


MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]


def month_label(month):
    try:
        year, m = month.split("-")
        return f"{MONTHS[int(m) - 1]} {year}"
    except (ValueError, IndexError):
        return month


def money(p):
    if p["price_min"] and p["price_max"]:
        return f"${p['price_min']}–{p['price_max']} a night"
    if p["price_min"]:
        return f"from ${p['price_min']} a night"
    return "price on request"


def home():
    with db.connect() as conn:
        users = conn.execute("""
        select u.id, u.name, u.home_base, p.month, (select count(*) from pick_items i where i.pick_id = p.id) as n
        from users u left join picks p on p.user_id = u.id
        where p.id is null or p.created_at = (select max(created_at) from picks where user_id = u.id)
        order by u.id
        """).fetchall()
        stats = conn.execute("""select count(*) filter (where status='done') as done,
                                       count(*) filter (where direct_booking) as direct,
                                       count(*) as total from properties""").fetchone()
    rows = "".join(
        f'<div class="card"><div class="rank">{month_label(u["month"]) if u["month"] else "—"}</div><div><h2><a class="user" href="/u/{u["id"]}">'
        f'{html.escape(u["name"])}</a></h2><div class="meta">{html.escape(u["home_base"])} · '
        f'{u["n"] or 0} picks</div></div></div>' for u in users)
    body = f"""<header><div class="kicker">Upstate · monthly picks</div>
<h1>Five places worth the <em>drive</em>.</h1>
<p class="lede">Chosen from {stats["direct"] or 0} stays you can book direct, checked page by page.</p></header>
<main>{rows or '<p class="empty">No one yet.</p>'}</main>
<footer>Index: {stats["done"] or 0} checked, {stats["direct"] or 0} bookable direct, of {stats["total"] or 0} candidates.
Prices are what the site said when it was read; confirm before booking.</footer>"""
    return page("Upstate", body)


def thumb(shot, name, label=""):
    """One small picture. `label` is what a reader needs when the picture is not another angle."""
    cls = 'plan' if (shot.get("floor_plan") or shot.get("site_map")) else ''
    cap = f'<figcaption>{html.escape(label)}</figcaption>' if label else ''
    alt = html.escape(shot.get("alt") or name)
    return (f'<figure><img class="{cls}" src="/photo/{html.escape(shot["file"])}" alt="{alt}" '
            f'loading="lazy">{cap}</figure>')


def user_page(uid):
    with db.connect() as conn:
        user = conn.execute("select * from users where id = %s", (uid,)).fetchone()
    if not user:
        return None
    pick, items = db.latest_picks(uid)
    if not pick:
        return page("Upstate", f"<header><h1>{html.escape(user['name'])}</h1>"
                               f"<p class='lede'>No picks yet for this person.</p></header>")
    cards = []
    for it in items:
        town = it["town"] or ""
        link = it["booking_url"] or it["url"] or ""
        watch = f'<p class="watch"><b>Watch</b> · {html.escape(it["watch"])}</p>' if it["watch"] else ""
        shots = [x for x in (it.get("photos") or []) if isinstance(x, dict) and x.get("file")]
        plans = [x for x in shots if x.get("floor_plan")]
        maps = [x for x in shots if x.get("site_map")]
        plain = [x for x in shots if not x.get("floor_plan") and not x.get("site_map")]
        hero = ""
        if plain or plans:
            first = (plain or plans)[0]
            hero = (f'<img class="hero" src="/photo/{html.escape(first["file"])}" '
                    f'alt="{html.escape(first.get("alt") or it["name"])}" loading="lazy">')
        thumbs = ([thumb(x, it["name"]) for x in plain[1:5]] + [thumb(x, it["name"], "Floor plan") for x in plans[:1]]
                  + [thumb(x, it["name"], "Site map") for x in maps[:1]])
        plan_row = ("<p class=\"watch\"><b>Floor plan</b> · the page mentions one, no picture to show</p>"
                    if not plans and it.get("floor_plan_possible") and not it.get("floor_plan") else "")
        gallery = f'<div class="thumbs">{"".join(thumbs)}</div>' if thumbs else ""
        cards.append(f"""<div class="card"><div class="rank">{it["rank"]:02d}</div><div>
{hero}<h2>{html.escape(it["name"])}</h2>
<div class="meta">{html.escape(town)} · {html.escape(it["kind"] or "stay")} · {money(it)}</div>
<p class="why">{html.escape(it["why"])}</p>{watch}{plan_row}{gallery}
<a class="book" href="{html.escape(link)}" rel="noopener">Book direct</a></div></div>""")
    body = f"""<header><div class="kicker">{html.escape(month_label(pick["month"]))} · {html.escape(user["home_base"])}</div>
<h1>{html.escape(user["name"])}, five for <em>{html.escape(month_label(pick["month"]))}</em>.</h1>
<p class="lede">{html.escape(pick["note"] or "")}</p></header>
<main>{''.join(cards)}</main>
<footer>Chosen by {html.escape(pick["model"] or "an agent")} from stays with a direct booking path.
Prices and availability were true when the page was read, not now. · <a href="/">everyone</a></footer>"""
    return page(f"Upstate · {user['name']}", body)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            return self.send(200, "ok", "text/plain")
        if url.path == "/api/picks":
            uid = int((parse_qs(url.query).get("user") or [0])[0])
            pick, items = db.latest_picks(uid)
            if not pick:
                return self.send(404, json.dumps({"error": "no picks"}), "application/json")
            payload = {"user": uid, "month": pick["month"], "note": pick["note"], "model": pick["model"],
                       "picks": [{**{k: it[k] for k in ("rank", "id", "name", "town", "kind", "price_min", "price_max",
                                                        "amenities", "why", "watch", "booking_url", "url")},
                                  "photos": photos.for_api(it.get("photos"), PUBLIC_BASE),
                                  "floor_plan": next((photos.public_url(x["file"], PUBLIC_BASE)
                                                      for x in (it.get("photos") or [])
                                                      if x.get("floor_plan")), None)}
                                 for it in items]}
            return self.send(200, json.dumps(payload, default=str), "application/json")
        if url.path.startswith("/photo/"):
            return self.photo(url.path.rsplit("/", 1)[-1])
        if url.path == "/":
            return self.send(200, home())
        if url.path.startswith("/u/"):
            try:
                uid = int(url.path.split("/")[2])
            except (IndexError, ValueError):
                return self.send(404, "not found", "text/plain")
            body = user_page(uid)
            return self.send(200, body) if body else self.send(404, "no such person", "text/plain")
        self.send(404, "not found", "text/plain")

    def photo(self, name):
        """A mirrored picture, served from disk. Cached hard: the name is a hash of the bytes."""
        if not PHOTO_NAME.match(name or "") or not (PHOTO_DIR / name).is_file():
            return self.send(404, "not found", "text/plain")
        data = (PHOTO_DIR / name).read_bytes()
        self.send_response(200)
        self.send_header("content-type", TYPES.get(name.rsplit(".", 1)[-1], "application/octet-stream"))
        self.send_header("content-length", str(len(data)))
        self.send_header("cache-control", "public, max-age=604800, immutable")
        self.end_headers()
        self.wfile.write(data)

    def send(self, code, body, ctype="text/html; charset=utf-8"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(data)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        if os.environ.get("UPSTATE_LOG"):
            super().log_message(fmt, *args)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="upstate.web")
    ap.add_argument("port", nargs="?", type=int, default=int(os.environ.get("PORT", "8080")))
    args = ap.parse_args(argv)
    db.init()
    print(f"http://127.0.0.1:{args.port}")
    ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
