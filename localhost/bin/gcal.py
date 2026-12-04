"""The Google Calendar of one account: which weekends its person is away. bin/front asks it.

Each account connects its own calendar, by signing in with Google and saying yes to one thing, reading events
(calendar.events.readonly). Google gives a refresh token for that one person, which bin/auth.py keeps in the accounts
file, and nothing here works for anyone with a key of the whole server: there is none. Of the events only when they
are and what kind they are is asked for, never a title, a place or a guest, and what is kept is a list of Fridays.

The server needs an OAuth client of its own, a web application whose redirect address is SITE/v1/calendar/callback:
GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in the environment of bin/front. Without them a calendar cannot be connected,
and the app says so. The standard library only."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

SCOPE = "https://www.googleapis.com/auth/calendar.events.readonly"
AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = os.environ.get("GOOGLE_TOKEN_URL") or "https://oauth2.googleapis.com/token"
REVOKE = os.environ.get("GOOGLE_REVOKE_URL") or "https://oauth2.googleapis.com/revoke"
EVENTS = os.environ.get("GOOGLE_EVENTS_URL") or "https://www.googleapis.com/calendar/v3/calendars/primary/events"
FIELDS = "nextPageToken,items(status,eventType,transparency,start,end,attendees(self,responseStatus))"
WEEKS = 16  # how far ahead the weekends are read
HOURS = 4  # of events with a time, inside one weekend, that make it a weekend away
NOT_AWAY = ("birthday", "workingLocation", "focusTime")


class Unset(Exception):
    """The server has no OAuth client of Google."""


class Gone(Exception):
    """Google no longer takes the token of this account: the person took the access back, or it ran out."""


def client():
    found = os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")
    if not all(found):
        raise Unset("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are not set")
    return found


def back(site):
    return f"{site}/v1/calendar/callback"


def url(site, state):
    """Where the person goes to say yes. `offline` and `consent` make Google give a refresh token each time."""
    return AUTH + "?" + urllib.parse.urlencode({"client_id": client()[0], "redirect_uri": back(site), "response_type": "code",
                                                "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state})


def post(address, fields):
    request = urllib.request.Request(address, urllib.parse.urlencode(fields).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=20) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            raise Gone(f"Google answered {e.code}") from None
        raise


def exchange(code, site):
    """The refresh token for the code that Google sent the person back with."""
    key, secret = client()
    token = post(TOKEN, {"code": code, "client_id": key, "client_secret": secret, "redirect_uri": back(site), "grant_type": "authorization_code"}).get("refresh_token")
    if not token:
        raise Gone("Google gave no refresh token")
    return token


def access(refresh):
    key, secret = client()
    return post(TOKEN, {"refresh_token": refresh, "client_id": key, "client_secret": secret, "grant_type": "refresh_token"})["access_token"]


def revoke(refresh):
    try:
        post(REVOKE, {"token": refresh})
    except (Gone, OSError, ValueError):
        pass  # it is removed here either way, and the person can take the access back at Google


def events(refresh, today=None):
    """When the events of the next WEEKS weeks are, and of what kind. Nothing else of them is asked for."""
    today = today or date.today()
    token, found, page = access(refresh), [], None
    for _ in range(20):
        ask = {"singleEvents": "true", "maxResults": "250", "fields": FIELDS, "timeMin": f"{today.isoformat()}T00:00:00Z",
               "timeMax": f"{(today + timedelta(weeks=WEEKS + 1)).isoformat()}T00:00:00Z", **({"pageToken": page} if page else {})}
        request = urllib.request.Request(EVENTS + "?" + urllib.parse.urlencode(ask), headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(request, timeout=20) as r:
                answer = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise Gone(f"Google answered {e.code}") from None
            raise
        found += answer.get("items") or []
        page = answer.get("nextPageToken")
        if not page:
            break
    return found


def counts(event):
    mine = next((a for a in event.get("attendees") or [] if a.get("self")), {})
    return event.get("status") != "cancelled" and mine.get("responseStatus") != "declined" and event.get("eventType") not in NOT_AWAY


def local(stamp):
    """The time of an event as its own clock shows it: a weekend is the weekend where the person is."""
    return datetime.fromisoformat(stamp[:19])


def away(found, today=None, nights=2):
    """The Fridays, as dates in text, of the weekends the person is away. A weekend is from Friday evening to the
    morning of the last day. The person is away when an event of whole days, two days or longer, covers a day between
    the first and the last (a trip), or when events with a time, not marked as free, fill HOURS of it or more."""
    today = today or date.today()
    friday = today + timedelta(days=(4 - today.weekday()) % 7)
    gone = []
    for week in range(WEEKS):
        first = friday + timedelta(weeks=week)
        last = first + timedelta(days=nights)
        start, end = datetime.combine(first, datetime.min.time()) + timedelta(hours=18), datetime.combine(last, datetime.min.time()) + timedelta(hours=12)
        hours = 0.0
        for event in filter(counts, found):
            try:
                if "date" in event["start"]:
                    a, b = date.fromisoformat(event["start"]["date"]), date.fromisoformat(event["end"]["date"])  # b is the day after the last
                    if (b - a).days >= 2 and a < last and b > first + timedelta(days=1):
                        hours = HOURS
                elif event.get("transparency") != "transparent":
                    a, b = local(event["start"]["dateTime"]), local(event["end"]["dateTime"])
                    hours += max(0.0, (min(b, end) - max(a, start)).total_seconds() / 3600)
                    if event.get("eventType") == "outOfOffice" and a < end and b > start:
                        hours = HOURS
            except (KeyError, TypeError, ValueError):
                continue
        if hours >= HOURS:
            gone.append(first.isoformat())
    return gone
