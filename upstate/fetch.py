"""Pages as text, and what one agent turn cost.

`page_text(url)` is the only network read in the pipeline that is not OSM. It is cached on disk so
that a retried turn, a resumed crawl and the evidence check all read the same bytes the model read.
"""
import html
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

CACHE = Path(os.environ.get("UPSTATE_CACHE", Path(__file__).resolve().parent.parent / "cache"))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
DROP = re.compile(r"(?is)<(script|style|noscript|svg|head)\b.*?</\1>")
TAGS = re.compile(r"(?s)<[^>]+>")
BLANKS = re.compile(r"\n{3,}")
SPACES = re.compile(r"[ \t\r\f\v]+")


def cache_path(key, page_no=1):
    return CACHE / "pages" / f"{re.sub(r'[^A-Za-z0-9._-]', '_', key)}-{page_no}.txt"


def strip_html(raw):
    text = DROP.sub(" ", raw)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|li|h[1-6]|tr|section|article)>", "\n", text)
    text = TAGS.sub(" ", text)
    text = html.unescape(text)
    text = SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return BLANKS.sub("\n\n", text).strip()


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={
        "user-agent": UA, "accept": "text/html,application/xhtml+xml", "accept-language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        body = resp.read(3_000_000)
        return resp.status, body.decode(charset, errors="replace"), resp.geturl()


def page_text(key, url, force=False, timeout=25):
    """(text, source) where source is 'cache', 'web' or an error string. Never raises."""
    path = cache_path(key)
    if path.exists() and not force:
        return path.read_text(errors="replace"), "cache"
    try:
        status, raw, final = fetch(url, timeout=timeout)
    except urllib.error.HTTPError as e:
        return "", f"http {e.code}"
    except Exception as e:  # dns, tls, timeout: the crawl records it and moves on
        return "", f"{type(e).__name__}: {e}"[:120]
    if status >= 400:
        return "", f"http {status}"
    text = strip_html(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {url}\n# final {final}\n# fetched {time.strftime('%Y-%m-%dT%H:%M:%S')}\n\n{text}")
    return text, "web"


def read_cached(key):
    path = cache_path(key)
    return path.read_text(errors="replace") if path.exists() else None
