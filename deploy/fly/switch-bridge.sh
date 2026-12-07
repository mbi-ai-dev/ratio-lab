#!/usr/bin/env bash
# Switch the bridge's upstream account:  deploy/fly/switch-bridge.sh univie|oeaw
#                                       deploy/fly/switch-bridge.sh --check
#
#   univie  u:ai of the University of Vienna (Catherine's account)
#   oeaw    aca-chat of the Austrian Academy of Sciences (Dietrich's account)
#
# Both deployments serve the same models, so the web app does not notice: it keeps
# talking to vfgh-bench-bridge.internal:8000 with the same key (UAI_API_KEY =
# AAI_BRIDGE_API_KEY), and its provider config and the protocol's config hashes stay the
# same. Use it when one account's monthly budget is used up: jobs that failed meanwhile
# are repeated with "retry failed" on the order.
#
# The credentials come from deploy/secrets/bridge-<profile>.env on this machine (not in
# git), lines AAI_BRIDGE_CLIENT_ID=… and AAI_BRIDGE_CLIENT_SECRET=…; other lines are
# ignored, and the bridge's own AAI_BRIDGE_API_KEY stays as it is. The script stages them
# and AAI_BRIDGE_PROFILE as secrets of the bridge app, redeploys the image it runs now,
# and, if the web app is running, checks that every u:ai model of the app's provider
# config is offered by the new account (--check does only that).
set -euo pipefail

app="vfgh-bench-bridge"
web_app="vfgh-bench"
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
usage="usage: $0 univie|oeaw  or  $0 --check"
profile="${1:?$usage}"

for tool in fly python3 base64; do
  command -v "$tool" >/dev/null || { echo "$tool is needed" >&2; exit 1; }
done

running() {  # true if a machine of the app is started
  fly machine list --app "$1" --json | python3 -c '
import json, sys
sys.exit(0 if any(m["state"] == "started" for m in json.load(sys.stdin)) else 1)
'
}

# runs on the web machine: GET /v1/models through the bridge, against the models of the
# app's provider "uai" (the one that points at the bridge)
read -r -d '' CHECK <<'PY' || true
import json, os, pathlib, sys, urllib.request
import yaml
cfg = yaml.safe_load(pathlib.Path(os.environ.get("BENCH_CONFIG", "/config/providers.yaml")).read_text())
prov = cfg["providers"]["uai"]
name = prov["api_key_secret"]
secret = pathlib.Path(os.environ.get("BENCH_SECRETS_DIR", "/run/secrets"), name)
key = secret.read_text().strip() if secret.exists() else os.environ[name]
req = urllib.request.Request(prov["base_url"].rstrip("/") + "/models",
                             headers={"Authorization": "Bearer " + key})
offered = {m["id"] for m in json.load(urllib.request.urlopen(req, timeout=60))["data"]}
wanted = {k: m["model"] for k, m in cfg["models"].items() if m.get("provider") == "uai"}
missing = {k for k, v in wanted.items() if v not in offered}
for k, v in sorted(wanted.items()):
    print(("missing " if k in missing else "ok      ") + k + " (" + v + ")")
sys.exit(1 if missing else 0)
PY

check() {
  # base64, so that no quoting has to survive the two shells on the way
  local encoded
  encoded="$(printf '%s\n' "$CHECK" | base64 -w0)"
  fly ssh console --app "$web_app" -C "sh -c 'echo $encoded | base64 -d | python -'"
}

if [[ "$profile" == --check ]]; then
  running "$web_app" || { echo "$web_app is not running: open the app first" >&2; exit 1; }
  check
  exit
fi
[[ "$profile" == univie || "$profile" == oeaw ]] || { echo "$usage" >&2; exit 2; }

env_file="$root/deploy/secrets/bridge-$profile.env"
[[ -r "$env_file" ]] || { echo "missing $env_file" >&2; exit 1; }
# read the two values without running the file
creds="$(python3 -c '
import sys
wanted = ("AAI_BRIDGE_CLIENT_ID", "AAI_BRIDGE_CLIENT_SECRET")
found = {}
for line in open(sys.argv[1]):
    name, sep, value = line.strip().removeprefix("export ").partition("=")
    if sep and name in wanted:
        found[name] = value.strip().strip("\x27\x22")
missing = [n for n in wanted if not found.get(n)]
if missing:
    sys.exit(sys.argv[1] + ": no " + ", ".join(missing))
print("\n".join(n + "=" + found[n] for n in wanted))
' "$env_file")"

image="$(fly machine list --app "$app" --json | python3 -c '
import json, sys
images = {m["config"]["image"] for m in json.load(sys.stdin)}
if len(images) != 1:
    sys.exit("expected one image on the bridge machines, found: " + ", ".join(images))
print(images.pop())
')"
web_was_running=0
if running "$web_app"; then web_was_running=1; fi

echo "switching $app to $profile, image $image"
printf '%s\nAAI_BRIDGE_PROFILE=%s\n' "$creds" "$profile" \
  | fly secrets import --app "$app" --stage
cd "$root"
fly deploy --config deploy/fly/bridge.toml --app "$app" --ha=false --image "$image"

if (( web_was_running )); then
  echo "checking the models of the new account"
  check
else
  echo "$web_app is not running: stopping the bridge again (check later with --check)"
  fly machine list --app "$app" --json | python3 -c '
import json, sys
print("\n".join(m["id"] for m in json.load(sys.stdin)))
' | xargs -r fly machine stop --app "$app"
fi
echo "$app now uses the $profile account"
