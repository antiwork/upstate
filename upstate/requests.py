"""Booking requests: Upstate does not book.

There is no checkout, no payment, no inventory. A request is a row in `booking_requests`; the email
that goes to the person whose shortlist it is (see `mail.py`) is what starts a real booking, and
their own agents carry it from there. Everything here validates before it writes, so a bad date or a
property that is not in the index never becomes a request someone has to clean up later.
"""
from datetime import date, datetime

from upstate import db

MAX_NIGHTS = 30
MAX_PARTY = 20


class RequestError(ValueError):
    """The request is not something Upstate can pass on — the message is meant for the caller."""


def _as_date(value, field):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise RequestError(f"{field} must be a date like 2026-12-12, got {value!r}")


def create(user_id, property_id, check_in, check_out, party=2, note=None, today=None):
    """Insert one request. Returns the stored row, the person and the property it names."""
    today = today or date.today()
    first = _as_date(check_in, "check_in")
    last = _as_date(check_out, "check_out")
    if last <= first:
        raise RequestError("check_out has to be after check_in")
    if first < today:
        raise RequestError(f"check_in {first} is in the past")
    if (last - first).days > MAX_NIGHTS:
        raise RequestError(f"stays longer than {MAX_NIGHTS} nights are not supported")
    try:
        party = int(party)
    except (TypeError, ValueError):
        raise RequestError(f"party must be a number, got {party!r}")
    if not 1 <= party <= MAX_PARTY:
        raise RequestError(f"party must be between 1 and {MAX_PARTY}")

    with db.connect() as conn:
        user = conn.execute("select id, name, email from users where id = %s", (user_id,)).fetchone()
        if not user:
            raise RequestError(f"no user {user_id}")
        prop = conn.execute(
            "select id, name, town, url, booking_url, direct_booking, status from properties where id = %s",
            (property_id,),
        ).fetchone()
        if not prop:
            raise RequestError(f"no property {property_id}")
        if prop["status"] != "done":
            raise RequestError(f"{prop['name']} is not in the index yet (status {prop['status']})")
        if prop["direct_booking"] is not True:
            raise RequestError(f"{prop['name']} has no direct booking path")
        row = conn.execute(
            """
            insert into booking_requests (user_id, property_id, check_in, check_out, party, note)
            values (%(user_id)s, %(property_id)s, %(check_in)s, %(check_out)s, %(party)s, %(note)s)
            on conflict (user_id, property_id, check_in, check_out) do update
              set note = coalesce(excluded.note, booking_requests.note)
            returning *
            """,
            {"user_id": user["id"], "property_id": prop["id"], "check_in": first,
             "check_out": last, "party": party, "note": note},
        ).fetchone()
    return row, user, prop


def list_requests(user_id=None, status=None, limit=50):
    sql = """
        select r.*, p.name as property, p.town, u.name as person, u.email
        from booking_requests r
        join properties p on p.id = r.property_id
        join users u on u.id = r.user_id
        where true
    """
    params = {"limit": limit}
    if user_id is not None:
        sql += " and r.user_id = %(user_id)s"
        params["user_id"] = user_id
    if status is not None:
        sql += " and r.status = %(status)s"
        params["status"] = status
    sql += " order by r.created_at desc limit %(limit)s"
    with db.connect() as conn:
        return conn.execute(sql, params).fetchall()


def mark(request_id, status, error=None):
    """`sent` once the email is away, `failed` with the reason the mailer gave, `cancelled` by hand."""
    if status not in ("pending", "sent", "failed", "cancelled"):
        raise RequestError(f"unknown status {status!r}")
    with db.connect() as conn:
        row = conn.execute(
            """
            update booking_requests
               set status = %(status)s,
                   error = %(error)s,
                   sent_at = case when %(status)s = 'sent' then now() else sent_at end
             where id = %(id)s
            returning *
            """,
            {"status": status, "error": error, "id": request_id},
        ).fetchone()
    if not row:
        raise RequestError(f"no request {request_id}")
    return row
