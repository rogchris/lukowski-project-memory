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
  rm -f "$work/memory.tar" "$work/refusal" "$work/qualification.yaml"
  rmdir "$work"
}
trap cleanup EXIT
export COMPOSE_PROJECT_NAME="$first"
if [ -n "${LPM_QUALIFIED_IMAGE:-}" ]; then
  cat > "$work/qualification.yaml" <<'YAML'
services:
  brain:
    image: "${LPM_QUALIFIED_IMAGE}"
YAML
  export COMPOSE_FILE="compose.yaml:$work/qualification.yaml"
  docker compose up --no-build --wait
else
  docker compose up --build --wait
fi
docker compose exec -T brain python -m lukowski_project_memory.demo plan
smoke() {
  docker compose exec -T brain python -m lukowski_project_memory.local token |
    uv run --locked --no-sync python examples/smoke.py
}
before=$(smoke)
docker compose stop
python3 examples/volume.py backup "$work/memory.tar"
export COMPOSE_PROJECT_NAME="$second"
if [ -z "${LPM_QUALIFIED_IMAGE:-}" ]; then docker compose build; fi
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
