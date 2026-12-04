"""The accounts of the app: an email and a password, passkeys, and the sessions of those signed in, with the waitlist
and the invites. bin/front asks it on each request, and bin/accounts is its command line.

An account reads and writes one state of `mote serve`, the state of its `user`, and no other. Making one takes an
invite, which `bin/accounts invite` makes: a link that makes one account within INVITE_DAYS. Anyone else can put an
email on the waitlist, and is told the same whether it was there or not. An invite may name a user, as a region file
names one, and its account reads that user's state; else the account gets a user of its own, which no region file
names, so no agent works for it, until `bin/accounts link` gives it one. All of it is one SQLite file outside the repo,
which the agents' container does not mount: $ACCOUNTS, or ~/.local/share/localhost/accounts.sqlite3. A password is kept
as its scrypt hash, a session, an invite and an agent token as the SHA-256 of their token, a passkey as its public key.
An agent token lets another agent of the person, Claude or one of their own, use the picks through MCP (bin/front's
/mcp): the account makes it in the app, sees it that once, and removes it there, and it works at /mcp and nowhere else.
Nothing sends mail, so an address is never checked, an invite goes out by hand, and a lost password is set again only with
`bin/accounts password`. Passkeys need py_webauthn; passwords need only the standard library."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import urllib.parse
from pathlib import Path

STORE = Path(os.environ.get("ACCOUNTS") or Path.home() / ".local" / "share" / "localhost" / "accounts.sqlite3")
SCRYPT = (2**14, 8, 5)  # n, r and p, as Django has them: 16 MB and about a tenth of a second for each hash
HASHING = threading.BoundedSemaphore(4)  # hashes at one time
TRIES, LOCKED = 5, 15 * 60  # wrong passwords for one email in LOCKED seconds, after which it waits LOCKED seconds
JOINS, ALL = 20, 1000  # new accounts in an hour, and accounts in all
WAITS, LISTED = 100, 10_000  # emails put on the waitlist in an hour, and emails on it in all
INVITE_DAYS = 14  # an invite not used in this many days is over
DAYS = 90  # a session not used for this many days is over
TOKENS = 10  # agent tokens of one account
NAME = "Localhost"  # what the phone shows when it makes a passkey
SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, password TEXT NOT NULL,
    user TEXT NOT NULL, handle TEXT NOT NULL UNIQUE, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
    created REAL NOT NULL, seen REAL NOT NULL);
CREATE TABLE IF NOT EXISTS passkeys (id TEXT PRIMARY KEY, account INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE,
    key BLOB NOT NULL, signs INTEGER NOT NULL, created REAL NOT NULL, used REAL);
CREATE TABLE IF NOT EXISTS invites (token TEXT PRIMARY KEY, user TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS waitlist (email TEXT PRIMARY KEY, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tokens (id TEXT PRIMARY KEY, token TEXT NOT NULL UNIQUE,
    account INTEGER NOT NULL REFERENCES accounts ON DELETE CASCADE, created REAL NOT NULL, used REAL);
CREATE TABLE IF NOT EXISTS calendars (account INTEGER PRIMARY KEY REFERENCES accounts ON DELETE CASCADE, refresh TEXT NOT NULL,
    created REAL NOT NULL, read REAL);
"""


class Refused(Exception):
    """What is not done, as the person is told it, with the status of the answer."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def text(data):
    """Bytes as WebAuthn writes them: base64url, with no padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def data(written):
    return base64.urlsafe_b64decode(written + "=" * (-len(written) % 4))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def address(email):
    """The email as it is kept, in lower case, or Refused."""
    email = str(email).strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise Refused(400, "That is not an email address.")
    return email


def hashed(password, salt=None, cost=SCRYPT):
    """The password as it is kept: scrypt$n$r$p$salt$hash."""
    salt = salt or secrets.token_bytes(16)
    n, r, p = cost
    if not HASHING.acquire(timeout=10):
        raise Refused(503, "Too busy. Try again in a moment.")
    try:
        key = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=64 * 2**20, dklen=64)
    finally:
        HASHING.release()
    return f"scrypt${n}${r}${p}${text(salt)}${text(key)}"


def matches(password, kept):
    _, n, r, p, salt, _ = kept.split("$")
    return hmac.compare_digest(hashed(password, data(salt), (int(n), int(r), int(p))), kept)


def webauthn():
    try:
        import webauthn as found
    except ImportError:
        raise Refused(501, "Passkeys are not set up here: pip install webauthn.") from None
    return found


class Accounts:
    """The store of accounts. `site` is the address people open the app at: passkeys are made for it alone."""

    def __init__(self, path=STORE, site="http://localhost"):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))
        self.db = sqlite3.connect(self.path, timeout=10, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.db.execute("PRAGMA foreign_keys = ON")
            self.db.executescript(SCHEMA)
        site = urllib.parse.urlsplit(site)
        self.origin, self.rp = f"{site.scheme}://{site.netloc}", site.hostname
        self.fails, self.joins, self.waits, self.tickets, self.stand_in = {}, [], [], {}, None

    def sql(self, query, *args):
        with self.lock:
            return self.db.execute(query, args).fetchall()

    def find(self, email):
        found = self.sql("SELECT * FROM accounts WHERE email = ?", str(email).strip().lower())
        return found[0] if found else None

    def join(self, email, password, invite=""):
        """A new account, made with an invite, which it uses up: the account reads the state of the user that the
        invite names, or of a user of its own. Its email leaves the waitlist."""
        email = address(email)
        if not 8 <= len(password) <= 1024:
            raise Refused(400, "A password has 8 characters or more.")
        self.invited(invite)
        now = time.time()
        with self.lock:
            self.joins = [at for at in self.joins if now - at < 3600]
            if len(self.joins) >= JOINS or self.sql("SELECT count(*) FROM accounts")[0][0] >= ALL:
                raise Refused(429, "No new accounts now. Try again later.")
            if self.find(email):
                raise Refused(409, "An account has this email. Sign in.")
            self.joins.append(now)
        kept = hashed(password)
        with self.lock:  # the invite is used once, by one account, even when two people send it at the same moment
            self.db.execute("BEGIN IMMEDIATE")
            try:
                found = self.invited(invite)
                self.db.execute("INSERT INTO accounts (email, password, user, handle, created) VALUES (?, ?, ?, ?, ?)",
                                (email, kept, found["user"] or "a-" + secrets.token_hex(6), text(secrets.token_bytes(16)), now))
                self.db.execute("DELETE FROM invites WHERE token = ?", (found["token"],))
                self.db.execute("DELETE FROM waitlist WHERE email = ?", (email,))
            except BaseException as e:
                if self.db.in_transaction:  # SQLite ends it itself after some errors
                    self.db.execute("ROLLBACK")
                if isinstance(e, sqlite3.IntegrityError):
                    raise Refused(409, "An account has this email. Sign in.") from None
                raise
            self.db.execute("COMMIT")
        return self.find(email)

    def invite(self, user=None):
        """A new invite: its token, which only the link has. It makes one account within INVITE_DAYS, which reads the
        state of `user` when it names one."""
        token, now = secrets.token_urlsafe(24), time.time()
        self.sql("DELETE FROM invites WHERE created < ?", now - INVITE_DAYS * 86400)
        self.sql("INSERT INTO invites VALUES (?, ?, ?)", digest(token), user or None, now)
        return token

    def invited(self, invite):
        """The invite of this token, while it is good."""
        if not invite:
            raise Refused(403, "Making an account takes an invite. Join the waitlist.")
        found = self.sql("SELECT * FROM invites WHERE token = ? AND created > ?", digest(str(invite)), time.time() - INVITE_DAYS * 86400)
        if not found:
            raise Refused(403, "This invite is used or out of date. Ask for a new one.")
        return found[0]

    def wait(self, email):
        """The email on the waitlist, unless an account has it. The answer is the same whether it was on the list, or
        an account has it, or neither, so it tells no one who waits or who has an account."""
        email, now = address(email), time.time()
        with self.lock:
            self.waits = [at for at in self.waits if now - at < 3600]
            if len(self.waits) >= WAITS or self.sql("SELECT count(*) FROM waitlist")[0][0] >= LISTED:
                raise Refused(429, "The waitlist is full for now. Try again later.")
            self.waits.append(now)
            self.sql("INSERT OR IGNORE INTO waitlist SELECT ?, ? WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE email = ?)",
                     email, now, email)

    def check(self, email, password):
        """The account of this email and password. Five wrong ones in 15 minutes, and the email waits 15 minutes."""
        email, now = str(email).strip().lower(), time.time()
        with self.lock:
            if len(self.fails) > 10_000:
                self.fails = {k: v for k, v in self.fails.items() if now - v[-1] < LOCKED}
            fails = self.fails[email] = [at for at in self.fails.get(email, []) if now - at < LOCKED]
            if len(fails) >= TRIES:
                raise Refused(429, "Too many tries. Wait 15 minutes, or sign in with a passkey.")
        found = self.find(email)
        if found and matches(password, found["password"]):
            with self.lock:
                self.fails.pop(email, None)
            return found
        if not found:  # as slow as a wrong password, so the time does not tell who has an account
            self.stand_in = self.stand_in or hashed(secrets.token_hex(8))
            matches(password, self.stand_in)
        with self.lock:
            self.fails.setdefault(email, []).append(now)
        raise Refused(401, "Wrong email or password.")

    def open(self, account):
        """A new session of the account: its token, which only the one signed in has."""
        token, now = secrets.token_urlsafe(32), time.time()
        self.sql("DELETE FROM sessions WHERE seen < ?", now - DAYS * 86400)
        self.sql("INSERT INTO sessions VALUES (?, ?, ?, ?)", digest(token), account["id"], now, now)
        return token

    def signed_in(self, token):
        """The account whose session this token is, or None."""
        if not token:
            return None
        now = time.time()
        found = self.sql("SELECT accounts.*, sessions.seen FROM sessions JOIN accounts ON accounts.id = sessions.account "
                         "WHERE token = ?", digest(token))
        if not found or now - found[0]["seen"] > DAYS * 86400:
            return None
        if now - found[0]["seen"] > 3600:
            self.sql("UPDATE sessions SET seen = ? WHERE token = ?", now, digest(token))
        return found[0]

    def close(self, token):
        self.sql("DELETE FROM sessions WHERE token = ?", digest(token or ""))

    def describe(self, account):
        """What the app shows of the account."""
        keys = self.sql("SELECT id, created, used FROM passkeys WHERE account = ? ORDER BY created", account["id"])
        tokens = self.sql("SELECT id, created, used FROM tokens WHERE account = ? ORDER BY created", account["id"])
        calendar = self.sql("SELECT created, read FROM calendars WHERE account = ?", account["id"])
        return {"email": account["email"], "passkeys": [dict(key) for key in keys], "tokens": [dict(made) for made in tokens],
                "calendar": dict(calendar[0]) if calendar else None}

    def connect(self, account, refresh):
        """Keep the token that Google gave for this account's own calendar. It is the one secret here that is kept as it
        is, because it must be sent to Google again; the file is the owner's alone and the agents never see it."""
        self.sql("INSERT OR REPLACE INTO calendars VALUES (?, ?, ?, NULL)", account["id"], refresh, time.time())

    def calendar(self, account):
        found = self.sql("SELECT refresh FROM calendars WHERE account = ?", account["id"])
        return found[0]["refresh"] if found else None

    def calendars(self):
        """[(account, refresh token)] of every account with a calendar."""
        return [(row, row["refresh"]) for row in self.sql("SELECT accounts.*, calendars.refresh FROM calendars JOIN accounts ON accounts.id = calendars.account")]

    def calendar_read(self, account):
        self.sql("UPDATE calendars SET read = ? WHERE account = ?", time.time(), account["id"])

    def disconnect(self, account):
        self.sql("DELETE FROM calendars WHERE account = ?", account["id"])

    def by_id(self, number):
        found = self.sql("SELECT * FROM accounts WHERE id = ?", number)
        return found[0] if found else None

    def remove(self, account):
        """The account, its sessions and its passkeys, gone."""
        self.sql("DELETE FROM accounts WHERE id = ?", account["id"])

    def link(self, email, user):
        if not self.sql("UPDATE accounts SET user = ? WHERE email = ? RETURNING id", user, str(email).strip().lower()):
            raise Refused(404, f"No account has the email {email}.")

    def set_password(self, email, password):
        """A new password, and every session of the account over."""
        if not 8 <= len(password) <= 1024:
            raise Refused(400, "A password has 8 characters or more.")
        found = self.find(email)
        if not found:
            raise Refused(404, f"No account has the email {email}.")
        self.sql("UPDATE accounts SET password = ? WHERE id = ?", hashed(password), found["id"])
        self.sql("DELETE FROM sessions WHERE account = ?", found["id"])

    def ticket(self, challenge, account=None):
        """A name for a challenge of WebAuthn, which the answer to it brings back within five minutes."""
        now = time.time()
        with self.lock:
            self.tickets = {name: kept for name, kept in self.tickets.items() if kept[2] > now}
            if len(self.tickets) >= 1000:
                raise Refused(503, "Too busy. Try again in a moment.")
            name = secrets.token_urlsafe(16)
            self.tickets[name] = (challenge, account, now + 300)
        return name

    def redeem(self, name, account=None):
        with self.lock:
            kept = self.tickets.pop(str(name), None)
        if not kept or kept[2] < time.time() or kept[1] != account:
            raise Refused(400, "That took too long. Try again.")
        return kept[0]

    def returned(self, name):
        """(the account, whether it asked from a browser) of a ticket for connecting a calendar, which Google brings back."""
        with self.lock:
            kept = self.tickets.pop(str(name), None)
        if not kept or kept[2] < time.time() or not isinstance(kept[0], tuple) or kept[0][0] != "calendar":
            raise Refused(400, "That took too long. Try again.")
        return self.by_id(kept[1]), kept[0][1]

    def passkey_options(self, account):
        """(ticket, the options of navigator.credentials.create) for a new passkey of the account."""
        found = webauthn()
        from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                              ResidentKeyRequirement, UserVerificationRequirement)
        held = self.sql("SELECT id FROM passkeys WHERE account = ?", account["id"])
        options = found.generate_registration_options(
            rp_id=self.rp, rp_name=NAME, user_id=data(account["handle"]), user_name=account["email"],
            user_display_name=account["email"], exclude_credentials=[PublicKeyCredentialDescriptor(id=data(k["id"])) for k in held],
            authenticator_selection=AuthenticatorSelectionCriteria(resident_key=ResidentKeyRequirement.REQUIRED,
                                                                   user_verification=UserVerificationRequirement.PREFERRED))
        return self.ticket(options.challenge, account["id"]), json.loads(found.options_to_json(options))

    def add_passkey(self, account, ticket, credential):
        found = webauthn()
        challenge = self.redeem(ticket, account["id"])
        try:
            made = found.verify_registration_response(credential=credential, expected_challenge=challenge,
                                                      expected_rp_id=self.rp, expected_origin=self.origin)
        except (found.helpers.exceptions.WebAuthnException, ValueError, KeyError, TypeError, AttributeError):
            raise Refused(400, "The passkey was not added. Try again.") from None
        try:
            self.sql("INSERT INTO passkeys VALUES (?, ?, ?, ?, ?, NULL)", text(made.credential_id), account["id"],
                     made.credential_public_key, made.sign_count, time.time())
        except sqlite3.IntegrityError:
            raise Refused(409, "This passkey is already added.") from None

    def remove_passkey(self, account, name):
        if not self.sql("DELETE FROM passkeys WHERE id = ? AND account = ? RETURNING id", name, account["id"]):
            raise Refused(404, "No such passkey.")

    def make_token(self, account):
        """A new agent token of the account, for /mcp. It is shown this once: only its SHA-256 is kept."""
        token = "lh_" + secrets.token_urlsafe(24)
        with self.lock:
            if self.sql("SELECT count(*) FROM tokens WHERE account = ?", account["id"])[0][0] >= TOKENS:
                raise Refused(409, f"An account has at most {TOKENS} tokens. Remove one first.")
            self.sql("INSERT INTO tokens VALUES (?, ?, ?, ?, NULL)", secrets.token_hex(6), digest(token), account["id"], time.time())
        return token

    def agent(self, token):
        """The account whose agent token this is, or None. A session's token is not one, nor is an agent token a session."""
        if not str(token or "").startswith("lh_"):
            return None
        found = self.sql("SELECT accounts.*, tokens.used FROM tokens JOIN accounts ON accounts.id = tokens.account WHERE token = ?",
                         digest(token))
        if not found:
            return None
        now = time.time()
        if not found[0]["used"] or now - found[0]["used"] > 3600:
            self.sql("UPDATE tokens SET used = ? WHERE token = ?", now, digest(token))
        return found[0]

    def remove_token(self, account, name):
        if not self.sql("DELETE FROM tokens WHERE id = ? AND account = ? RETURNING id", name, account["id"]):
            raise Refused(404, "No such token.")

    def sign_in_options(self):
        """(ticket, the options of navigator.credentials.get), for any passkey made here."""
        found = webauthn()
        from webauthn.helpers.structs import UserVerificationRequirement
        options = found.generate_authentication_options(rp_id=self.rp, user_verification=UserVerificationRequirement.PREFERRED)
        return self.ticket(options.challenge), json.loads(found.options_to_json(options))

    def passkey(self, ticket, credential):
        """The account whose passkey signed this challenge."""
        found = webauthn()
        challenge = self.redeem(ticket)
        given = credential if isinstance(credential, dict) else {}
        key = self.sql("SELECT passkeys.*, accounts.handle FROM passkeys JOIN accounts ON accounts.id = passkeys.account "
                       "WHERE passkeys.id = ?", str(given.get("id") or ""))
        if not key:
            raise Refused(401, "This passkey is of no account here.")
        answer = given.get("response")
        key, handle = key[0], answer.get("userHandle") if isinstance(answer, dict) else None
        try:
            done = found.verify_authentication_response(
                credential=given, expected_challenge=challenge, expected_rp_id=self.rp, expected_origin=self.origin,
                credential_public_key=key["key"], credential_current_sign_count=key["signs"])
        except (found.helpers.exceptions.WebAuthnException, ValueError, KeyError, TypeError, AttributeError):
            raise Refused(401, "The passkey did not sign in. Try again.") from None
        if handle and handle != key["handle"]:
            raise Refused(401, "The passkey did not sign in. Try again.")
        self.sql("UPDATE passkeys SET signs = ?, used = ? WHERE id = ?", done.new_sign_count, time.time(), key["id"])
        return self.sql("SELECT * FROM accounts WHERE id = ?", key["account"])[0]
