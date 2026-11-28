"""What a turn cost, counted from what mote already leaves on disk, and the cap that stops a run.

mote writes `sessions/<id>.usage` beside each transcript: one JSON object per model call with the
tokens in, out, read from cache and written to cache. `prices.json` (or UPSTATE_PRICES) holds the
dollars per million tokens; the numbers below are a starting point to overwrite with the real card.
The cap is enforced on both dollars and tokens, so a wrong price cannot let a run continue.
"""
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_PRICES = {
    "claude-haiku-5-5": {"in": 1.0, "out": 5.0, "read": 0.1, "write": 1.25},
    "claude-sonnet-5-5": {"in": 3.0, "out": 15.0, "read": 0.3, "write": 3.75},
    "claude-opus-5-5": {"in": 15.0, "out": 75.0, "read": 1.5, "write": 18.75},
}

ROOT = Path(__file__).resolve().parent.parent


def prices():
    path = os.environ.get("UPSTATE_PRICES")
    table = dict(DEFAULT_PRICES)
    p = Path(path) if path else ROOT / "prices.json"
    if p.exists():
        table.update(json.loads(p.read_text()))
    return table


def usd(model, tokens):
    rate = prices().get(model) or {"in": 15.0, "out": 75.0, "read": 1.5, "write": 18.75}
    total = (tokens.get("in", 0) * rate["in"] + tokens.get("out", 0) * rate["out"]
             + tokens.get("read", 0) * rate.get("read", 0) + tokens.get("write", 0) * rate.get("write", 0))
    return round(total / 1_000_000, 4)


@dataclass
class Turn:
    """One `mote "<prompt>"` in a session of its own."""
    session: str = ""
    tokens: dict = field(default_factory=dict)
    usd: float = 0.0
    stdout: str = ""
    stderr: str = ""
    rc: int = 0

    @property
    def sent(self):
        return sum(self.tokens.get(k, 0) for k in ("in", "read", "write")) + self.tokens.get("out", 0)


def session_usage(home, since, model):
    """The newest session that started after `since`: its id, its tokens, its dollars."""
    best = None
    sessions = Path(home) / "sessions"
    for usage in sessions.glob("*-*.usage"):
        if usage.stat().st_mtime < since - 2:
            continue
        if best is None or usage.stat().st_mtime > best.stat().st_mtime:
            best = usage
    if best is None:
        return Turn()
    tokens = {}
    for line in best.read_text(errors="replace").splitlines():
        try:
            call = json.loads(line)
        except ValueError:
            continue
        for k, v in call.items():
            if k != "secs" and isinstance(v, (int, float)):
                tokens[k] = tokens.get(k, 0) + int(v)
    return Turn(session=best.stem, tokens=tokens, usd=usd(model, tokens))


class Budget:
    """Dollars and tokens for one process: refuse the next turn when either is spent."""

    def __init__(self, max_usd, max_tokens):
        self.max_usd, self.max_tokens = float(max_usd), int(max_tokens)
        self.usd = 0.0
        self.tokens = 0
        self.turns = 0

    def add(self, turn):
        self.usd = round(self.usd + turn.usd, 4)
        self.tokens += turn.sent
        self.turns += 1

    def left(self):
        if self.usd >= self.max_usd:
            return False, f"spent ${self.usd:.2f} of ${self.max_usd:.2f}"
        if self.tokens >= self.max_tokens:
            return False, f"sent {self.tokens:,} of {self.max_tokens:,} tokens"
        return True, ""

    def as_dict(self):
        return {"turns": self.turns, "usd": self.usd, "tokens": self.tokens,
                "left_usd": round(max(0.0, self.max_usd - self.usd), 4)}


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")
