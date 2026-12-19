#!/usr/bin/env bash
# Runs bench_pairs.py inside Docker Linux arm64 with fixed limits.
# usage: docker_bench.sh <Dockerfile> <context_dir> <base_dir> <branch_dir> -- <bench_pairs.py args>
#   base_dir is mounted at /base, branch_dir at /branch, the kit at /kit (read-only).
#   SETUP (optional): command run inside the container in /base and then /branch before measuring,
#     e.g. SETUP='python -m venv .venv-linux && .venv-linux/bin/pip install -q -e .'
#     A macOS venv or build does not run in Linux: build each side here, in its own directory.
#   CPUS (default 4), MEMORY (default 8g); swap is disabled by setting it equal to MEMORY.
set -euo pipefail
[ $# -ge 6 ] && [ "$5" = "--" ] || { echo "usage: $0 <Dockerfile> <context_dir> <base_dir> <branch_dir> -- <bench args>" >&2; exit 2; }
DOCKERFILE=$1; CONTEXT=$2; BASE=$(cd "$3" && pwd); BRANCH=$(cd "$4" && pwd); shift 5
KIT=$(cd "$(dirname "$0")" && pwd)
CPUS=${CPUS:-4}; MEMORY=${MEMORY:-8g}
# A stopped daemon is a setup step, not a missing environment: say how to start it.
if ! DOCKER_ERR=$(docker info 2>&1 >/dev/null); then
  echo "$DOCKER_ERR" >&2
  echo "docker info failed. If the daemon is stopped, start it (open -a Docker), wait until 'docker info' answers and rerun: a stopped daemon is not a reason for INCONCLUSIVE." >&2
  exit 3
fi
IID=$(mktemp)
docker build --platform linux/arm64 -f "$DOCKERFILE" --iidfile "$IID" "$CONTEXT" >&2
IMAGE=$(cat "$IID"); rm -f "$IID"  # immutable image id: concurrent runs cannot swap images
echo "# docker: linux/arm64 VM on $(sysctl -n machdep.cpu.brand_string 2>/dev/null || uname -m), --cpus $CPUS --memory $MEMORY (no swap), image $IMAGE" >&2
docker run --rm --platform linux/arm64 --cpus "$CPUS" --memory "$MEMORY" --memory-swap "$MEMORY" \
  -v "$BASE":/base -v "$BRANCH":/branch -v "$KIT":/kit:ro -e SETUP="${SETUP:-}" "$IMAGE" \
  bash -c 'set -e; if [ -n "$SETUP" ]; then (cd /base && bash -c "$SETUP"); (cd /branch && bash -c "$SETUP"); fi; exec python3 /kit/bench_pairs.py "$@"' _ "$@"
