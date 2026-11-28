"""The session of the person the picks are for, and its state. This is how picks that are made in a calendar session
reach the display that the app reads: `mote serve` keeps one session for each `user`, the name of its file ends in a
mark made from that name, and `mote state` writes to the session that MOTE_SESSION names. So a script that knows the
user can set that user's display from any session, and no turn runs for it."""
import hashlib
import json
import os
import subprocess
import time

import lib

SESSIONS = lib.HOME / "sessions"


def path(user):
    """The session file of a user, as `mote serve` finds it: the newest file with the mark of the name, or a new one."""
    mark = hashlib.sha256(str(user).encode()).hexdigest()[:12]
    found = sorted(SESSIONS.glob(f"*-{mark}.*"))
    name = found[-1].name.split(".")[0] if found else f"{time.strftime('%Y%m%d-%H%M%S')}-{mark}"
    return SESSIONS / f"{name}.jsonl"


def state(user):
    try:
        return json.loads(path(user).with_suffix(".state.json").read_text())
    except (OSError, ValueError):
        return {}


def diff(user, patch):
    """Change only what is different in the display of a user's session: a key replaces its value, null removes it."""
    SESSIONS.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(["mote", "state", "diff", json.dumps(patch)], capture_output=True, text=True,
                          env={**os.environ, "MOTE_HOME": str(lib.HOME), "MOTE_SESSION": str(path(user))})
    if done.returncode:
        raise SystemExit(f"mote state diff failed: {done.stderr.strip() or done.stdout.strip()}")
