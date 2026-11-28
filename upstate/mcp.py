"""An MCP server over stdio: the interface other agents use to read Upstate and file a request.

The web page and the phone app are views onto the same tables; this is the contract that matters,
because the people who use Upstate already have agents. Tools:

  monthly_picks     one person's shortlist for a month (default: the newest one)
  search_stays      the index, filtered — region, town, price ceiling, one amenity
  pending_requests  what has been asked for, and whether the email went out
  request_booking   writes a booking_requests row; the email to the person starts the real booking

Run it with `python -m upstate.mcp` and point an MCP client at that command. Transport is
newline-delimited JSON-RPC 2.0 on stdin/stdout, which is what every MCP client speaks.
"""
import json
import os
import sys

from upstate import db, photos, requests

PROTOCOL_VERSION = "2025-06-18"
PUBLIC_BASE = os.environ.get("UPSTATE_PUBLIC_BASE", "").rstrip("/")
SERVER = {"name": "upstate", "version": "0.2.0"}

TOOLS = [
    {
        "name": "monthly_picks",
        "description": "One person's monthly shortlist: five stays they can book direct, with the reason "
                       "each was chosen and the one thing to check before booking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user": {"type": "integer", "description": "user id (see the users table)"},
                "month": {"type": "string", "description": "YYYY-MM; defaults to the newest shortlist"},
            },
            "required": ["user"],
        },
    },
    {
        "name": "search_stays",
        "description": "Search the index of stays with a direct booking path. Returns rows, cheapest first.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "region": {"type": "string"},
                "town": {"type": "string"},
                "max_price": {"type": "integer", "description": "nightly ceiling, in dollars"},
                "amenity": {"type": "string", "description": "e.g. hot tub, fireplace, pets"},
                "limit": {"type": "integer", "default": 20, "maximum": 100},
            },
        },
    },
    {
        "name": "request_booking",
        "description": "Ask for a stay. This does not book anything: it records the request and the person "
                       "is emailed, so their own agent can take it from there.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "user": {"type": "integer"},
                "property_id": {"type": "integer"},
                "check_in": {"type": "string", "description": "YYYY-MM-DD"},
                "check_out": {"type": "string", "description": "YYYY-MM-DD"},
                "party": {"type": "integer", "default": 2},
                "note": {"type": "string"},
            },
            "required": ["user", "property_id", "check_in", "check_out"],
        },
    },
    {
        "name": "pending_requests",
        "description": "Requests already filed, newest first, with whether the email to the person has gone out.",
        "inputSchema": {
            "type": "object",
            "properties": {"user": {"type": "integer"}, "status": {"type": "string"}, "limit": {"type": "integer"}},
        },
    },
]


def _text(payload):
    return [{"type": "text", "text": json.dumps(payload, default=str, ensure_ascii=False)}]


def tool_monthly_picks(args):
    user_id = args.get("user")
    if user_id is None:
        raise ValueError("user is required")
    with db.connect() as conn:
        if args.get("month"):
            row = conn.execute("select * from picks where user_id = %s and month = %s",
                               (user_id, args["month"])).fetchone()
            items = conn.execute(
                """select i.rank, i.why, i.watch, p.* from pick_items i join properties p on p.id = i.property_id
                   where i.pick_id = %s order by i.rank""", (row["id"],)).fetchall() if row else []
        else:
            row, items = db.latest_picks(user_id)
    if not row:
        raise ValueError(f"no shortlist for user {user_id}")
    return {
        "user": user_id,
        "month": row["month"],
        "note": row["note"],
        "model": row["model"],
        "picks": [
            {
                "rank": i["rank"],
                "id": i["id"],
                "name": i["name"],
                "town": i["town"],
                "kind": i["kind"],
                "price_min": i["price_min"],
                "price_max": i["price_max"],
                "amenities": i["amenities"],
                "photos": photos.for_api(i.get("photos"), PUBLIC_BASE),
                "floor_plan": next((photos.public_url(x["file"], PUBLIC_BASE) for x in (i.get("photos") or [])
                                    if x.get("floor_plan")), None),
                "site_map": next((photos.public_url(x["file"], PUBLIC_BASE) for x in (i.get("photos") or [])
                                  if x.get("site_map")), None),
                "floor_plan_possible": bool(i.get("floor_plan_possible")),
                "why": i["why"],
                "watch": i["watch"],
                "booking_url": i["booking_url"] or i["url"],
            }
            for i in items
        ],
    }


def tool_search_stays(args):
    sql = """select id, name, town, region, kind, price_min, price_max, sleeps, amenities, booking_url, url,
                    photos, floor_plan
             from properties where status = 'done' and direct_booking is true"""
    params = {"limit": min(int(args.get("limit") or 20), 100)}
    if args.get("region"):
        sql += " and region ilike %(region)s"
        params["region"] = f"%{args['region']}%"
    if args.get("town"):
        sql += " and town ilike %(town)s"
        params["town"] = f"%{args['town']}%"
    if args.get("max_price"):
        sql += " and (price_min is null or price_min <= %(max_price)s)"
        params["max_price"] = int(args["max_price"])
    if args.get("amenity"):
        sql += " and exists (select 1 from unnest(amenities) a where a ilike %(amenity)s)"
        params["amenity"] = f"%{args['amenity']}%"
    sql += " order by coalesce(price_min, 100000), name limit %(limit)s"
    with db.connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    stays = [{**row, "photos": photos.for_api(row.get("photos"), PUBLIC_BASE),
              "floor_plan": next((photos.public_url(x["file"], PUBLIC_BASE) for x in (row.get("photos") or [])
                                  if x.get("floor_plan")), row.get("floor_plan"))} for row in rows]
    return {"count": len(stays), "stays": stays}


def tool_request_booking(args):
    try:
        row, user, prop = requests.create(
            user_id=args.get("user"),
            property_id=args.get("property_id"),
            check_in=args.get("check_in"),
            check_out=args.get("check_out"),
            party=args.get("party", 2),
            note=args.get("note"),
        )
    except requests.RequestError as e:
        raise ValueError(str(e))
    return {
        "request": {"id": row["id"], "status": row["status"], "check_in": row["check_in"],
                    "check_out": row["check_out"], "party": row["party"]},
        "property": {"id": prop["id"], "name": prop["name"], "town": prop["town"],
                     "booking_url": prop["booking_url"] or prop["url"]},
        "person": {"id": user["id"], "name": user["name"], "email": user["email"]},
        "next": "The person is emailed so they (or their agent) can complete the booking directly with "
                "the property. Upstate never takes payment and never holds inventory.",
    }


def tool_pending_requests(args):
    rows = requests.list_requests(user_id=args.get("user"), status=args.get("status"),
                                  limit=int(args.get("limit") or 20))
    return {"count": len(rows), "requests": rows}


HANDLERS = {
    "monthly_picks": tool_monthly_picks,
    "search_stays": tool_search_stays,
    "request_booking": tool_request_booking,
    "pending_requests": tool_pending_requests,
}


def _error(msg_id, code, message):
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def handle(message):
    """One JSON-RPC message in, one response out (or None for a notification)."""
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}

    if method == "initialize":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER,
        }}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        handler = HANDLERS.get(name)
        if not handler:
            return _error(msg_id, -32602, f"unknown tool {name!r}")
        try:
            payload = handler(params.get("arguments") or {})
        except ValueError as e:
            return {"jsonrpc": "2.0", "id": msg_id,
                    "result": {"content": _text({"error": str(e)}), "isError": True}}
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"content": _text(payload), "isError": False}}
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if msg_id is None:
        return None
    return _error(msg_id, -32601, f"unknown method {method!r}")


def main(argv=None):
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            out.write(json.dumps(_error(None, -32700, "parse error")) + "\n")
            out.flush()
            continue
        response = handle(message)
        if response is not None:
            out.write(json.dumps(response, default=str) + "\n")
            out.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
