#!/usr/bin/env python3
"""Tiny App Store Connect API client: ES256 JWT via the openssl binary, then plain REST.

Reads ASC_KEY_ID, ASC_ISSUER_ID, ASC_KEY_PATH from the environment, so the key never
enters this file. Usage:

    python3 scripts/asc.py get /v1/apps
    python3 scripts/asc.py post /v1/bundleIds '<json body>'
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

API = "https://api.appstoreconnect.apple.com"


def _b64(raw: bytes) -> str:
    import base64

    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _der_to_raw(der: bytes) -> bytes:
    """ECDSA DER signature -> 32-byte r || 32-byte s."""
    if der[0] != 0x30:
        raise ValueError("not a DER sequence")
    i, out = 2, []
    for _ in range(2):
        if der[i] != 0x02:
            raise ValueError("not a DER integer")
        ln = der[i + 1]
        val = der[i + 2 : i + 2 + ln]
        i += 2 + ln
        out.append(val.lstrip(b"\x00").rjust(32, b"\x00"))
    return out[0] + out[1]


def token() -> str:
    key_id = os.environ["ASC_KEY_ID"]
    issuer = os.environ["ASC_ISSUER_ID"]
    key_path = os.path.expanduser(os.environ["ASC_KEY_PATH"])
    now = int(time.time())
    header = _b64(json.dumps({"alg": "ES256", "kid": key_id, "typ": "JWT"}, separators=(",", ":")).encode())
    claims = _b64(
        json.dumps({"iss": issuer, "iat": now, "exp": now + 900, "aud": "appstoreconnect-v1"}, separators=(",", ":")).encode()
    )
    signing_input = f"{header}.{claims}".encode()
    with tempfile.NamedTemporaryFile() as f:
        f.write(signing_input)
        f.flush()
        der = subprocess.run(
            ["openssl", "dgst", "-sha256", "-sign", key_path, f.name],
            check=True,
            capture_output=True,
        ).stdout
    return f"{header}.{claims}.{_b64(_der_to_raw(der))}"


def call(method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token()}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    method = sys.argv[1].upper()
    path = sys.argv[2]
    body = json.loads(sys.argv[3]) if len(sys.argv) > 3 else None
    status, payload = call(method, path, body)
    print(status)
    print(json.dumps(payload, indent=2)[:6000])
    return 0 if 200 <= status < 300 else 1


if __name__ == "__main__":
    raise SystemExit(main())
