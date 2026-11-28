#!/usr/bin/env python3
"""Upload the built IPA, attach it to a version, fill the listing and submit for review.

Needs the app record to exist in App Store Connect first (Apple's API refuses to create apps).
Run:  python3 scripts/ship_ios.py --ipa /tmp/Upstate-export/Upstate.ipa --version 0.1.0 [--submit]

Every step is idempotent: re-running after a failure picks up where it stopped.
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import asc  # noqa: E402

BUNDLE = "com.gumroad.upstate"
LOCALE = "en-US"


def find_app():
    st, body = asc.call("GET", f"/v1/apps?filter[bundleId]={BUNDLE}")
    if st != 200:
        raise SystemExit(f"ASC refused app lookup: {st} {body}")
    data = body.get("data") or []
    if not data:
        raise SystemExit(
            f"No app record for {BUNDLE} yet. Create it once at appstoreconnect.apple.com "
            "(Apps → + → New App → iOS → name, this bundle id, SKU upstate-ios)."
        )
    return data[0]["id"], data[0]["attributes"]["name"]


def upload(ipa: str):
    key_id, issuer = os.environ["ASC_KEY_ID"], os.environ["ASC_ISSUER_ID"]
    print(f"uploading {ipa} …", flush=True)
    p = subprocess.run(
        ["xcrun", "altool", "--upload-app", "-f", ipa, "-t", "ios",
         "--apiKey", key_id, "--apiIssuer", issuer],
        capture_output=True, text=True,
    )
    print(p.stdout.strip()[-600:] or p.stderr.strip()[-600:])
    if p.returncode != 0 and "UPLOAD SUCCEEDED" not in (p.stdout + p.stderr):
        raise SystemExit("upload failed")


def wait_for_build(app_id: str, timeout_min: int = 45):
    """Apple needs ~10-30 min to process an upload before it can be attached."""
    deadline = time.time() + timeout_min * 60
    while time.time() < deadline:
        st, body = asc.call("GET", f"/v1/builds?filter[app]={app_id}&limit=5&sort=-uploadedDate")
        if st == 200 and body.get("data"):
            b = body["data"][0]
            state = b["attributes"].get("processingState")
            print(f"build {b['attributes'].get('version')} state={state}", flush=True)
            if state == "VALID":
                return b["id"]
            if state == "INVALID":
                raise SystemExit("Apple marked the build INVALID — see the email")
        time.sleep(60)
    raise SystemExit("gave up waiting for the build to finish processing")


def upsert_version(app_id: str, version: str):
    st, body = asc.call("GET", f"/v1/apps/{app_id}/appStoreVersions?filter[platform]=IOS&limit=10")
    for v in body.get("data", []):
        if v["attributes"]["versionString"] == version:
            print("version exists:", version, v["attributes"]["appStoreState"])
            return v["id"]
    st, body = asc.call(
        "POST",
        "/v1/appStoreVersions",
        {"data": {"type": "appStoreVersions",
                  "attributes": {"platform": "IOS", "versionString": version, "copyright": "2026 Gumroad, Inc."},
                  "relationships": {"app": {"data": {"type": "apps", "id": app_id}}}}},
    )
    if st != 201:
        raise SystemExit(f"could not create version: {st} {json.dumps(body)[:400]}")
    print("version created:", version)
    return body["data"]["id"]


def attach_build(version_id: str, build_id: str):
    st, body = asc.call(
        "PATCH",
        f"/v1/appStoreVersions/{version_id}/relationships/build",
        {"data": {"type": "builds", "id": build_id}},
    )
    print("attach build:", st, "" if st < 300 else json.dumps(body)[:300])


def fill_listing(version_id: str, notes: str, description: str, keywords: str):
    st, body = asc.call("GET", f"/v1/appStoreVersions/{version_id}/appStoreVersionLocalizations")
    loc = next((l for l in body.get("data", []) if l["attributes"]["locale"] == LOCALE), None)
    payload = {
        "data": {
            "type": "appStoreVersionLocalizations",
            "id": loc["id"] if loc else None,
            "attributes": {"locale": LOCALE, "whatsNew": notes, "description": description, "keywords": keywords},
        }
    }
    if loc:
        st, body = asc.call("PATCH", f"/v1/appStoreVersionLocalizations/{loc['id']}",
                            {"data": {"type": "appStoreVersionLocalizations", "id": loc["id"],
                                      "attributes": payload["data"]["attributes"]}})
        print("listing updated:", st)
    else:
        payload["data"]["relationships"] = {"appStoreVersion": {"data": {"type": "appStoreVersions", "id": version_id}}}
        payload["data"].pop("id")
        st, body = asc.call("POST", "/v1/appStoreVersionLocalizations", payload)
        print("listing created:", st)


def submit(app_id: str, version_id: str):
    st, body = asc.call("POST", "/v1/reviewSubmissions",
                        {"data": {"type": "reviewSubmissions",
                                  "attributes": {"platform": "IOS"},
                                  "relationships": {"app": {"data": {"type": "apps", "id": app_id}}}}})
    if st != 201:
        raise SystemExit(f"review submission failed: {st} {json.dumps(body)[:600]}")
    sub_id = body["data"]["id"]
    st, body = asc.call("POST", "/v1/reviewSubmissionItems",
                        {"data": {"type": "reviewSubmissionItems",
                                  "relationships": {
                                      "reviewSubmission": {"data": {"type": "reviewSubmissions", "id": sub_id}},
                                      "appStoreVersion": {"data": {"type": "appStoreVersions", "id": version_id}}}}})
    if st != 201:
        err = body.get("errors", [{}])[0]
        meta = err.get("meta", {}).get("associatedErrors")
        raise SystemExit(f"could not add version to review: {st} {err.get('detail')} {meta or ''}")
    st, body = asc.call("PATCH", f"/v1/reviewSubmissions/{sub_id}",
                        {"data": {"type": "reviewSubmissions", "id": sub_id, "attributes": {"submitted": True}}})
    print("submitted for review:", st)
    if st >= 300:
        print(json.dumps(body)[:600])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ipa", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--submit", action="store_true")
    ap.add_argument("--skip-upload", action="store_true")
    a = ap.parse_args()

    app_id, name = find_app()
    print(f"app {name} ({app_id})")
    if not a.skip_upload:
        upload(a.ipa)
    build_id = wait_for_build(app_id)
    version_id = upsert_version(app_id, a.version)
    attach_build(version_id, build_id)
    fill_listing(
        version_id,
        notes="First build: the December 2026 shortlist, five stays in the Catskills and Hudson Valley.",
        description=pathlib.Path("mobile/STORE.md").read_text().split("## Description")[1].split("## Keywords")[0].strip(),
        keywords="travel,weekend,getaway,catskills,hudson valley,cabins,inns,direct booking,shortlist",
    )
    if a.submit:
        submit(app_id, version_id)
    else:
        print("prepared only; re-run with --submit to send it to App Review")


if __name__ == "__main__":
    main()
