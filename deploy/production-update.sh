#!/usr/bin/env bash
set -euo pipefail
umask 077

expected_sha="${1:-}"
if [[ ! "$expected_sha" =~ ^[0-9a-f]{40}$ ]]; then
  echo 'Expected a full Git commit SHA.' >&2
  exit 1
fi

app_dir=/opt/got/apps/souplas
backup_root=/opt/got/backups/souplas
cd "$app_dir"

if [[ "$(git branch --show-current)" != main || -n "$(git status --porcelain)" ]]; then
  echo 'Production checkout must be clean and on main.' >&2
  exit 1
fi

test -f .env.production
test -f compose.prod.yaml
git fetch origin main
if [[ "$(git rev-parse FETCH_HEAD)" != "$expected_sha" ]]; then
  echo 'The tested commit is no longer the main branch head.' >&2
  exit 1
fi

if docker info >/dev/null 2>&1; then
  docker_cmd=(docker)
else
  sudo -n docker info >/dev/null
  docker_cmd=(sudo -n docker)
fi
compose=("${docker_cmd[@]}" compose --env-file .env.production -f compose.prod.yaml)

install -d -m 700 "$backup_root"
backup_dir="$(mktemp -d "$backup_root/$(date -u +%Y%m%dT%H%M%SZ)-${expected_sha:0:12}-XXXXXX")"
"${compose[@]}" exec -T db pg_dump -U souplas -d souplas -Fc < /dev/null > "$backup_dir/database.dump"
if [[ -d var/media ]]; then
  tar -C var -czf "$backup_dir/media.tar.gz" media
fi
install -m 600 .env.production "$backup_dir/.env.production"

umask 022
git merge --ff-only "$expected_sha"
umask 077
if [[ "$(git rev-parse HEAD)" != "$expected_sha" ]]; then
  echo 'Production checkout did not advance to the tested commit.' >&2
  exit 1
fi
"${compose[@]}" config --quiet
"${compose[@]}" up -d --build

for attempt in {1..30}; do
  if curl -fsS --max-time 5 https://souplas.ht/api/v1/health/ready >/dev/null &&
     curl -fsS --max-time 5 https://souplas.ht/fr >/dev/null &&
     curl -fsS --max-time 5 https://souplas.ht/fr/informations/a-propos >/dev/null; then
    echo "Deployed $expected_sha; backup: $backup_dir"
    exit 0
  fi
  sleep 5
done

echo 'Deployment started, but public health checks did not pass.' >&2
"${compose[@]}" ps -a >&2
exit 1
