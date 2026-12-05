#!/bin/sh
# Build the signed Android App Bundle (AAB) for Google Play, on this Mac, with Gradle.
#
#   sh scripts/build-android.sh
#
# What it needs:
#   - the upload keystore and its passwords, in ~/.hermes/secrets/upstate-upload.env
#     (UPSTATE_KEYSTORE, UPSTATE_KEY_ALIAS, UPSTATE_KEYSTORE_PASSWORD, UPSTATE_KEY_PASSWORD)
#   - JDK 17, the Android SDK, and node
#
# The Android project is generated, never committed: `npx expo prebuild` makes it from app.json, so the
# release signing config below is written into the generated file on every run and cannot be lost with it.
#
# Play signs the app itself (Play App Signing): this key is the UPLOAD key only, and the first AAB that
# reaches Play enrolls it. Losing it means asking Play for a new upload key.
set -eu

HERE=$(cd "$(dirname "$0")/.." && pwd)
cd "$HERE"

SECRETS=${UPSTATE_SECRETS:-$HOME/.hermes/secrets/upstate-upload.env}
# The site the app talks to; bin/front serves it. Compiled into the bundle, holds no key.
API_URL=${EXPO_PUBLIC_API_URL:-https://iocaihost.com}

export JAVA_HOME=${JAVA_HOME:-/opt/homebrew/Cellar/openjdk@17/17.0.18/libexec/openjdk.jdk/Contents/Home}
export ANDROID_HOME=${ANDROID_HOME:-$HOME/Library/Android/sdk}
export PATH=$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$PATH

test -f "$SECRETS" || { echo "no keystore settings at $SECRETS" >&2; exit 1; }
set -a
. "$SECRETS"
set +a
export EXPO_PUBLIC_API_URL=$API_URL

[ -d node_modules ] || npm ci --no-audit --no-fund

# `expo prebuild` rewrites the start scripts in package.json to the `expo run:*` ones. That is not part of
# this build, so package.json is put back exactly as it was.
cp package.json /tmp/package.json.upstate-build
npx expo prebuild --platform android --no-install
cp /tmp/package.json.upstate-build package.json
rm -f /tmp/package.json.upstate-build

# Sign the release build with the upload key. `expo prebuild` writes a release buildType that signs with
# the debug key, which Play refuses; this puts the real one in, from the environment loaded above.
python3 - <<'PY'
import pathlib
p = pathlib.Path('android/app/build.gradle')
s = p.read_text()
if 'UPSTATE_KEYSTORE' in s:
    print('signing already configured')
    raise SystemExit
old_sig = "    signingConfigs {\n        debug {"
new_sig = (
    "    signingConfigs {\n"
    "        release {\n"
    '            def ks = System.getenv("UPSTATE_KEYSTORE")\n'
    "            if (ks) {\n"
    "                storeFile file(ks)\n"
    '                storePassword System.getenv("UPSTATE_KEYSTORE_PASSWORD")\n'
    '                keyAlias System.getenv("UPSTATE_KEY_ALIAS")\n'
    '                keyPassword System.getenv("UPSTATE_KEY_PASSWORD")\n'
    "            }\n"
    "        }\n"
    "        debug {"
)
assert old_sig in s, 'signingConfigs block not found: expo prebuild changed the template'
s = s.replace(old_sig, new_sig, 1)
old_rel = "            signingConfig signingConfigs.debug\n            def enableShrinkResources"
new_rel = (
    '            signingConfig System.getenv("UPSTATE_KEYSTORE") '
    "? signingConfigs.release : signingConfigs.debug\n"
    "            def enableShrinkResources"
)
assert old_rel in s, 'release buildType not found: expo prebuild changed the template'
s = s.replace(old_rel, new_rel, 1)
p.write_text(s)
print('signing configured with the upload key')
PY

cd android
./gradlew bundleRelease --no-daemon

AAB=app/build/outputs/bundle/release/app-release.aab
test -f "$AAB" || { echo "no AAB at $AAB" >&2; exit 1; }
echo
echo "AAB: $(cd "$(dirname "$AAB")" && pwd)/$(basename "$AAB")"
echo "sha256: $(shasum -a 256 "$AAB" | cut -d' ' -f1)"
echo "package: $(python3 -c "import json;print(json.load(open('$HERE/app.json'))['expo']['android']['package'])")"
