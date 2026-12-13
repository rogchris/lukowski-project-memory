#!/bin/sh
# Run only in CI or on a machine with a free demo port.
set -eu
work=$(mktemp -d)
first="brain-source-${work##*.}"
first=$(echo "$first" | tr A-Z a-z)
second="$first-restore"
cleanup() {
  docker compose -p "$first" down -v
  docker compose -p "$second" down -v
  rm -f "$work/memory.tar" "$work/refusal"
  rmdir "$work"
}
trap cleanup EXIT
export COMPOSE_PROJECT_NAME="$first"
docker compose up --build --wait
docker compose exec -T brain python -m lukowski_project_memory.demo plan
smoke() {
  docker compose exec -T brain python -m lukowski_project_memory.local token |
    uv run --locked --no-sync python examples/smoke.py
}
before=$(smoke)
docker compose stop
python3 examples/volume.py backup "$work/memory.tar"
export COMPOSE_PROJECT_NAME="$second"
docker compose build
python3 examples/volume.py restore "$work/memory.tar"
docker compose up --wait
docker compose exec -T brain python -m lukowski_project_memory.demo review
after=$(smoke)
test "$before" = "$after"
docker compose stop
if python3 examples/volume.py restore "$work/memory.tar" 2>"$work/refusal"; then
  echo "Restore overwrote a populated volume" >&2
  exit 1
fi
grep -q "Restore requires an empty volume" "$work/refusal"
