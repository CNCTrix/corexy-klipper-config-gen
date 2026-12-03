#!/usr/bin/env bash
# Clone Klipper at the revision this project is verified against.
#
#   bash tools/clone_klipper.sh <destination> [--latest]
#
# Pinned by default so a CI run tests the same Klipper the docs claim. The
# weekly klipper-latest workflow passes --latest so upstream changes show up as
# a failing job instead of in a user's printer.cfg.
#
# Environment:
#   KLIPPER_REF  override the pinned commit
set -euo pipefail

PINNED=e6c3e65fd583f2759f60dbec20a559e45d08fbd3   # 2026-11-28
DEST=${1:?usage: clone_klipper.sh <destination> [--latest]}
MODE=${2:-}
REF=${KLIPPER_REF:-$PINNED}

if [ "$MODE" = "--latest" ]; then
    REF=master
elif [ "$MODE" != "" ]; then
    printf 'unknown option %s; only --latest is accepted\n' "$MODE" >&2
    exit 2
fi

rm -rf "$DEST"
mkdir -p "$DEST"
git -C "$DEST" init -q
git -C "$DEST" remote add origin https://github.com/Klipper3d/klipper.git
git -C "$DEST" fetch -q --depth 1 origin "$REF"
git -C "$DEST" checkout -q --detach FETCH_HEAD
printf 'Klipper at %s\n' "$(git -C "$DEST" rev-parse --short HEAD)"
