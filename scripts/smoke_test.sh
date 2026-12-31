#!/usr/bin/env bash
# Checks the running Docker stack the way a browser uses it: every request goes
# through nginx on one origin. Usage: scripts/smoke_test.sh http://localhost
set -euo pipefail
base="${1:-http://localhost}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

fail() { echo "FAIL: $1"; [ -f "$tmp/body" ] && head -c 500 "$tmp/body"; exit 1; }

# expect NAME STATUS TEXT curl-args...
expect() {
  local name="$1" want="$2" text="$3" got; shift 3
  got="$(curl -sS -o "$tmp/body" -w '%{http_code}' "$@")"
  [ "$got" = "$want" ] || fail "$name returned $got, expected $want"
  grep -qF "$text" "$tmp/body" || fail "$name did not contain: $text"
  echo "ok: $name"
}

# The built app must not add /api twice or call the visitor's own port 8000.
curl -fsS "$base/" -o "$tmp/index.html"
asset="$(grep -oE '/assets/[^"]+\.js' "$tmp/index.html" | head -1)"
[ -n "$asset" ] || fail "no script found in index.html"
curl -fsS "$base$asset" -o "$tmp/app.js"
if grep -qE '/api/api|localhost:8000' "$tmp/app.js"; then fail "wrong API address in the build"; fi
echo "ok: API address in the build"

expect "consent page" 200 '<div id="root">' "$base/consent"
expect "health" 200 '' "$base/health"

json='Content-Type: application/json'
login='{"email":"smoke@example.com","password":"smoke-test-pass"}'
expect "sign up" 201 'smoke@example.com' -H "$json" -d "$login" "$base/auth/register"
expect "log in" 200 'access_token' -H "$json" -d "$login" "$base/auth/login"
token="$(sed -E 's/.*"access_token":"([^"]+)".*/\1/' "$tmp/body")"
auth="Authorization: Bearer $token"

expect "current user" 200 'smoke@example.com' -H "$auth" "$base/auth/me"
expect "scan quota" 200 'daily_cap' -H "$auth" "$base/api/scans/quota"
expect "subscription" 200 'free' -H "$auth" "$base/api/billing/subscription"

# Over nginx's 1 MB default, and sent without consent: the app must refuse it.
head -c 3000000 /dev/zero > "$tmp/meal.png"
expect "scan without consent" 403 'CONSENT_REQUIRED' \
  -H "$auth" -F "image=@$tmp/meal.png;type=image/png" "$base/api/scans"

expect "give consent" 200 '"data_processing_opt_in":true' -H "$auth" -H "$json" \
  -d '{"data_processing_opt_in":true,"model_training_opt_in":false}' "$base/consent/"

expect "scan list" 200 '"items":[' -H "$auth" "$base/api/scans"
expect "diary range" 200 '"days":[' -H "$auth" \
  "$base/api/diary/range?start=2026-01-01&end=2026-01-31"

# Password guessing is stopped, and a made-up forwarding header does not help.
bad='{"email":"smoke@example.com","password":"wrong-password"}'
for n in $(seq 1 12); do
  code="$(curl -sS -o "$tmp/body" -w '%{http_code}' -H "$json" \
    -H "X-Forwarded-For: 203.0.113.$n" -d "$bad" "$base/auth/login")"
done
[ "$code" = 429 ] || fail "repeated bad logins returned $code, expected 429"
echo "ok: login limit"
echo "All smoke checks passed"
