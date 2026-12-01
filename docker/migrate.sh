#!/usr/bin/env bash
# =============================================================================
# Move the HRD System MySQL volume onto /mnt/data
# =============================================================================
# Copies every file in the database volume to /mnt/data/docker-volumes/<name>,
# then replaces the volume with one of the same name bind-mounted from that
# directory. docker-compose.yml and deploy.sh stay as they are; MySQL reads
# and writes the SSD from then on, and the root-disk copy is removed.
#
# Usage (as root on the server):
#   ./migrate.sh
#
# A .tar.gz of the old volume is written to /mnt/data/docker-volume-backups
# first. If anything fails before the old volume is removed, the stack is
# started again on the untouched old volume. Rerunning after a successful
# migration does nothing.
#
# ALLOW_UNMOUNTED=1 skips the check that /mnt/data is a different disk from
# Docker's data root.
# =============================================================================

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${ROOT}"

COMPOSE_PROJECT="docker-hrd-system"
VOLUME_KEY="hrd_system_db"
VOLUME_NAME="hrd-system-db"

# --down stops the ensure-running sidecar first so it cannot restart MySQL.
stop_stack() {
  ./deploy.sh --down
}

DATA_ROOT="/mnt/data"
TARGET="${DATA_ROOT}/docker-volumes/${VOLUME_NAME}"
BACKUP_DIR="${DATA_ROOT}/docker-volume-backups"
BACKUP_FILE="${BACKUP_DIR}/${VOLUME_NAME}-$(date +%Y%m%d-%H%M%S).tar.gz"

ROLLBACK_ARMED=0
CREATED_TARGET=0

die() {
  echo "Error: $*" >&2
  exit 1
}

deploy() {
  ./deploy.sh
}

create_bind_volume() {
  docker volume create --driver local \
    --opt type=none --opt o=bind --opt device="${TARGET}" \
    --label com.docker.compose.project="${COMPOSE_PROJECT}" \
    --label com.docker.compose.volume="${VOLUME_KEY}" \
    "${VOLUME_NAME}" >/dev/null
}

target_is_empty() {
  [[ ! -e "${TARGET}" ]] || [[ -z "$(ls -A "${TARGET}")" ]]
}

file_listing() {
  (cd "$1" && find . -printf '%P %y %U %G %m %s\n' | sort)
}

on_exit() {
  local rc=$?
  if [[ "${rc}" -ne 0 && "${ROLLBACK_ARMED}" -eq 1 ]]; then
    echo "==> Migration failed. The old volume ${VOLUME_NAME} was not changed." >&2
    rm -f "${BACKUP_FILE}"
    if [[ "${CREATED_TARGET}" -eq 1 ]]; then
      rm -rf "${TARGET}"
    fi
    echo "==> Starting the stack again on the old volume..." >&2
    deploy || echo "Error: ./deploy.sh failed too; start the stack by hand." >&2
  fi
  exit "${rc}"
}
trap on_exit EXIT

# --- preflight ---------------------------------------------------------------
[[ "${EUID}" -eq 0 ]] || die "run as root; the volume files belong to the MySQL user."
command -v docker >/dev/null 2>&1 || die "docker is not installed."
docker info >/dev/null 2>&1 || die "Docker daemon is not running."
[[ -d "${DATA_ROOT}" ]] || die "${DATA_ROOT} does not exist."

if [[ "${ALLOW_UNMOUNTED:-0}" != 1 ]]; then
  docker_root="$(docker info -f '{{.DockerRootDir}}')"
  data_fs="$(findmnt -n -o SOURCE --target "${DATA_ROOT}")"
  docker_fs="$(findmnt -n -o SOURCE --target "${docker_root}")"
  if [[ "${data_fs}" == "${docker_fs}" ]]; then
    die "${DATA_ROOT} (${data_fs}) is on the same disk as ${docker_root}.
Mount the SSD on ${DATA_ROOT} first. If Docker's data root is already on the
SSD, the volume is already there. Set ALLOW_UNMOUNTED=1 to copy anyway."
  fi
fi

echo "=============================================="
echo "Move ${VOLUME_NAME} to ${TARGET}"
echo "=============================================="

if docker volume inspect "${VOLUME_NAME}" >/dev/null 2>&1; then
  current_device="$(docker volume inspect -f '{{index .Options "device"}}' "${VOLUME_NAME}" 2>/dev/null || true)"
  if [[ "${current_device}" == "${TARGET}" ]]; then
    echo "Already migrated: ${VOLUME_NAME} is stored in ${TARGET}."
    exit 0
  fi
else
  echo "==> Volume ${VOLUME_NAME} does not exist yet; creating it on ${DATA_ROOT}."
  target_is_empty || die "${TARGET} is not empty; move it aside first."
  mkdir -p "${TARGET}"
  create_bind_volume
  deploy
  exit 0
fi

target_is_empty || die "${TARGET} is not empty; move it aside first."

OLD_MOUNTPOINT="$(docker volume inspect -f '{{.Mountpoint}}' "${VOLUME_NAME}")"
[[ -d "${OLD_MOUNTPOINT}" ]] || die "volume directory ${OLD_MOUNTPOINT} not found."

volume_bytes="$(du -sb "${OLD_MOUNTPOINT}" | cut -f1)"
avail_bytes="$(df --output=avail -B1 "${DATA_ROOT}" | tail -n1 | tr -d ' ')"
needed_bytes=$(( volume_bytes * 22 / 10 ))
echo "Volume size: $(numfmt --to=iec "${volume_bytes}")"
echo "Free on ${DATA_ROOT}: $(numfmt --to=iec "${avail_bytes}") (need about $(numfmt --to=iec "${needed_bytes}"))"
(( avail_bytes >= needed_bytes )) || die "not enough free space on ${DATA_ROOT}."

# --- stop --------------------------------------------------------------------
ROLLBACK_ARMED=1
echo "==> Stopping the stack (the volume is kept)..."
stop_stack

if [[ -n "$(docker ps -aq --filter "volume=${VOLUME_NAME}")" ]]; then
  docker ps -a --filter "volume=${VOLUME_NAME}" --format '  {{.Names}} {{.Status}}' >&2
  die "containers above still use ${VOLUME_NAME}; remove them and rerun."
fi

# --- backup and copy ---------------------------------------------------------
mkdir -p "${BACKUP_DIR}" "${TARGET}"
CREATED_TARGET=1

echo "==> Writing backup ${BACKUP_FILE}..."
tar --numeric-owner -czf "${BACKUP_FILE}" -C "${OLD_MOUNTPOINT}" .

echo "==> Copying volume data to ${TARGET}..."
cp -a "${OLD_MOUNTPOINT}/." "${TARGET}/"

echo "==> Verifying the copy..."
if ! diff -r --no-dereference "${OLD_MOUNTPOINT}" "${TARGET}" >/dev/null; then
  die "file contents differ between ${OLD_MOUNTPOINT} and ${TARGET}."
fi
if ! diff <(file_listing "${OLD_MOUNTPOINT}") <(file_listing "${TARGET}") >/dev/null; then
  die "file list, owners or permissions differ between ${OLD_MOUNTPOINT} and ${TARGET}."
fi
echo "    $(file_listing "${TARGET}" | wc -l) entries match."

# --- swap the volume ---------------------------------------------------------
echo "==> Replacing ${VOLUME_NAME} with a volume bound to ${TARGET}..."
docker volume rm "${VOLUME_NAME}" >/dev/null
ROLLBACK_ARMED=0

if ! create_bind_volume; then
  die "could not create the new volume. The data is in ${TARGET}
(backup: ${BACKUP_FILE}). Fix the error and rerun ./migrate.sh."
fi

# --- start -------------------------------------------------------------------
echo "==> Starting the stack on the new volume..."
if ! deploy; then
  die "./deploy.sh failed. The data is in ${TARGET} (backup: ${BACKUP_FILE}).
Fix the error and run ./deploy.sh again."
fi

echo ""
echo "=============================================="
echo "Migration complete"
echo "=============================================="
echo "Volume:  ${VOLUME_NAME}"
echo "Device:  $(docker volume inspect -f '{{index .Options "device"}}' "${VOLUME_NAME}")"
df -h "${TARGET}"
echo ""
docker ps -a --filter "volume=${VOLUME_NAME}" --format 'table {{.Names}}\t{{.Status}}'
echo ""
echo "Backup:  ${BACKUP_FILE}"
echo "Delete the backup once the app shows its data:"
echo "  rm ${BACKUP_FILE}"
echo "=============================================="
