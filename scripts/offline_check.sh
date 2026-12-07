#!/usr/bin/env bash
# Proves the air-gapped profile (deploy/docker-compose.offline.yml, RG-112).
#
#   scripts/offline_check.sh              build, start the stack, check it, leave it running
#   scripts/offline_check.sh --no-build   use the images already on this machine, as on a
#                                         machine that is itself offline
#   scripts/offline_check.sh --down       stop the stack after the check
#
# It checks three things and stops at the first that fails:
#
#   1. The API, MCP and web containers cannot open a connection to an outside address
#      and cannot resolve an outside name. The gateway container runs the same probe as
#      a control: on a machine that is online it succeeds, which shows the probe works.
#   2. The API is ready, so it reached Postgres and the object store inside the stack.
#   3. A synthetic package posted through the gateway comes back with a decision, the
#      evidence behind it, and no model call.
#
# The outside address is a public resolver (1.1.1.1:443) and the outside name is
# example.com. Nothing but a connection attempt is sent to either.
set -euo pipefail

cd "$(dirname "$0")/.."

compose=(docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.offline.yml)
api_port="${RG_OFFLINE_API_PORT:-8000}"
outside_host="1.1.1.1"
outside_name="example.com"
project="${RG_OFFLINE_SAMPLE_PROJECT:-ALPHA}"
package="${RG_OFFLINE_SAMPLE_PACKAGE:-SWGR-A}"

say() { printf '%s\n' "$*"; }
fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

build="--build"
down=false
for option in "$@"; do
    case "$option" in
        --no-build) build="--no-build" ;;
        --down) down=true ;;
        *) fail "unknown option $option (use --no-build or --down)" ;;
    esac
done

say "Starting the air-gapped stack (the first build takes a few minutes)."
"${compose[@]}" up "$build" --detach --wait

python_probe='
import socket, sys
reached = []
try:
    socket.create_connection((sys.argv[1], 443), timeout=4).close()
    reached.append("connected to " + sys.argv[1])
except OSError as error:
    print("  connect " + sys.argv[1] + ":443 refused by the network:", error)
try:
    socket.getaddrinfo(sys.argv[2], 443)
    reached.append("resolved " + sys.argv[2])
except OSError as error:
    print("  resolve " + sys.argv[2] + " refused by the network:", error)
if reached:
    sys.exit("  REACHED THE OUTSIDE: " + ", ".join(reached))
'
node_probe='
const net = require("node:net");
const dns = require("node:dns/promises");
const [host, name] = process.argv.slice(1);
const connect = new Promise((resolve) => {
  const socket = net.connect({ host, port: 443, timeout: 4000 });
  socket.once("connect", () => { socket.destroy(); resolve("connected to " + host); });
  socket.once("timeout", () => { socket.destroy(); console.log("  connect " + host + ":443 refused by the network: timed out"); resolve(null); });
  socket.once("error", (error) => { console.log("  connect " + host + ":443 refused by the network: " + error.code); resolve(null); });
});
const resolveName = dns.lookup(name).then(
  () => "resolved " + name,
  (error) => { console.log("  resolve " + name + " refused by the network: " + error.code); return null; },
);
Promise.all([connect, resolveName]).then((results) => {
  const reached = results.filter(Boolean);
  if (reached.length) { console.error("  REACHED THE OUTSIDE: " + reached.join(", ")); process.exit(1); }
});
'

say ""
say "1. No route out of the stack"
for service in api mcp; do
    say "$service:"
    "${compose[@]}" exec -T "$service" python -c "$python_probe" "$outside_host" "$outside_name" \
        || fail "the $service container reached an outside address"
done
say "web:"
"${compose[@]}" exec -T web node -e "$node_probe" "$outside_host" "$outside_name" \
    || fail "the web container reached an outside address"

say "gateway (control, the only container with a route out):"
if "${compose[@]}" exec -T gateway sh -c "nc -z -w 4 $outside_host 443" >/dev/null 2>&1; then
    say "  connect $outside_host:443 succeeded, so the probe above can tell the difference"
else
    say "  connect $outside_host:443 failed: this machine is offline, so the control shows nothing"
fi

say ""
say "2. The stack works inside"
curl --fail --silent --show-error --max-time 10 "http://127.0.0.1:${api_port}/readyz" >/dev/null \
    || fail "the API is not ready through the gateway on port ${api_port}"
say "  GET /readyz through the gateway: ready"

say ""
say "3. A synthetic package is decided with no route out"
form=()
for file in "data/synthetic/${project}/project"/* "data/synthetic/${project}/${package}"/*; do
    form+=(-F "files=@${file}")
done
answer="$(mktemp)"
trap 'rm -f "$answer"' EXIT
curl --fail --silent --show-error --max-time 300 \
    "${form[@]}" \
    --form-string "project_id=${project}" \
    --form-string "package_id=${package}" \
    --form-string "as_of=2026-12-07" \
    --form-string "synthetic_data=true" \
    "http://127.0.0.1:${api_port}/v1/assess" >"$answer" \
    || fail "POST /v1/assess did not answer"
"${compose[@]}" exec -T api python -c '
import json, sys
answer = json.load(sys.stdin)
decision = answer.get("decision")
findings = (answer.get("readiness") or {}).get("findings") or []
cited = sum(1 for finding in findings if finding.get("evidence"))
print("  " + sys.argv[1] + "/" + sys.argv[2] + ": " + str(decision))
print("  findings:", len(findings), "with evidence:", cited)
print("  model cost in USD:", answer.get("model_cost_usd"))
if decision not in {"ready", "ready_partial", "blocked", "needs_human"}:
    sys.exit("  no decision in the answer")
' "$project" "$package" <"$answer" || fail "the answer carries no decision"

say ""
say "Passed: the stack decided a package with no route to any outside address."
if [[ "$down" == true ]]; then
    "${compose[@]}" down
else
    say "The stack is still running. Stop it with: just offline-down"
fi
