#!/usr/bin/env bash
# Deploy a version of the u:ai bridge to fly.io:  deploy/fly/deploy-bridge.sh 0.4.1
#
# The bridge image is built by its own CI (github.com/mbi-ai-dev/academic-ai-bridge) and
# published, public, on ghcr.io for each release tag vX.Y.Z. The script deploys it by
# digest. If the web app is not running, the bridge is stopped again afterwards:
# `bench all` starts it when needed.
set -euo pipefail

version="${1:?usage: $0 <bridge version, e.g. 0.4.0>}"
app="vfgh-bench-bridge"
web_app="vfgh-bench"
repo="ghcr.io/mbi-ai-dev/academic-ai-bridge"
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"

for tool in skopeo fly python3; do
  command -v "$tool" >/dev/null || { echo "$tool is needed" >&2; exit 1; }
done

# the tag's digest (a multi-platform index), and a check that it has linux/amd64
src="docker://$repo:$version"
digest="$(skopeo inspect --no-creds --format '{{.Digest}}' "$src")"
[[ "$digest" == sha256:* ]] || { echo "no image $repo:$version" >&2; exit 1; }
skopeo inspect --no-creds --raw "$src" | python3 -c '
import json, sys
d = json.load(sys.stdin)
platforms = [m.get("platform", {}) for m in d.get("manifests", [])]
ok = not platforms or any(p.get("os") == "linux" and p.get("architecture") == "amd64"
                          for p in platforms)
sys.exit(0 if ok else "no linux/amd64 image in the index")
'

# the upstream account (profile and credentials) is set by switch-bridge.sh, not here
fly secrets list --app "$app" --json | python3 -c '
import json, sys
names = {s["name"] if isinstance(s, dict) else s for s in json.load(sys.stdin)}
sys.exit(0 if "AAI_BRIDGE_PROFILE" in names else
         "no AAI_BRIDGE_PROFILE on the bridge: run deploy/fly/switch-bridge.sh univie|oeaw first")
'

echo "deploying $repo@$digest"
cd "$root"
fly deploy --config deploy/fly/bridge.toml --app "$app" --ha=false --image "$repo@$digest"

web_state="$(fly machine list --app "$web_app" --json | python3 -c '
import json, sys
print(" ".join(m["state"] for m in json.load(sys.stdin)))
')"
if [[ " $web_state " != *" started "* ]]; then
  echo "$web_app is not running: stopping the bridge again"
  fly machine list --app "$app" --json | python3 -c '
import json, sys
print("\n".join(m["id"] for m in json.load(sys.stdin)))
' | xargs -r fly machine stop --app "$app"
fi
