#!/usr/bin/env bash
# Run the project's checks on this Linux host, on real hardware instead of a
# CI runner: unit suite, the 900-bundle matrix, the compatibility docs, then
# Klipper's own config parser and klippy loader with hand-built MCU
# dictionaries. Prints one PASS/FAIL/SKIP line per stage and exits non-zero if
# a stage fails.
#
#   tools/host_check.sh
#
# Environment:
#   PYTHON           interpreter to use (default: python3, else python)
#   HOST_CHECK_WORK  scratch directory (default: /tmp/corexy-host-check)
#   KLIPPER_DIR      existing Klipper checkout to reuse instead of cloning
#
# The Klipper stages need git, make and the ARM toolchain; without them the
# script prints what to install and skips those stages. Nothing is written
# inside the checkout.
set -uo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd) || exit 1
WORK=${HOST_CHECK_WORK:-${TMPDIR:-/tmp}/corexy-host-check}
LOGS=$WORK/logs
mkdir -p "$LOGS" "$WORK/out" || exit 1
cd "$ROOT" || exit 1

SUMMARY=""
FAILED=0
SKIPPED=0

record() { SUMMARY="${SUMMARY}$1|$2|${3:-}"$'\n'; }

run() { # run <stage> <log> -- <command...>
    local name=$1 log=$2
    shift 2
    [ "${1:-}" = "--" ] && shift
    printf '==> %s\n' "$name"
    if "$@" >"$log" 2>&1; then
        record "$name" PASS
        return 0
    else
        local rc=$?
        record "$name" FAIL "exit $rc, see $log"
    fi
    FAILED=$((FAILED + 1))
    tail -n 25 "$log" | sed 's/^/    /'
    return "$rc"
}

hint_install() {
    cat <<'EOF'
Debian/Ubuntu: sudo apt install git build-essential gcc-arm-none-eabi binutils-arm-none-eabi libnewlib-arm-none-eabi python3-venv python3-dev libffi-dev
Fedora:        sudo dnf install git make gcc arm-none-eabi-gcc arm-none-eabi-newlib libffi-devel python3-devel
Arch:          sudo pacman -S git base-devel arm-none-eabi-gcc arm-none-eabi-newlib python-virtualenv
EOF
}

build_dict() { # build <config> <output-name>
    ( cd "$KLIPPER" \
        && cp "test/configs/$1" .config \
        && make olddefconfig \
        && make \
        && cp out/klipper.dict "$WORK/$2" \
        && make clean )
}

KLIPPER=""

klipper_check() {
    local missing="" tool
    for tool in git make arm-none-eabi-gcc; do
        command -v "$tool" >/dev/null 2>&1 || missing="$missing $tool"
    done
    "$PYTHON" -c 'import venv, ensurepip' >/dev/null 2>&1 \
        || missing="$missing python3-venv"
    if [ -n "$missing" ]; then
        printf '==> Klipper checks skipped: missing%s\n' "$missing"
        hint_install | sed 's/^/    /'
        record "Klipper parser + loader" SKIP "missing$missing"
        SKIPPED=$((SKIPPED + 1))
        return
    fi

    KLIPPER=${KLIPPER_DIR:-$WORK/klipper}
    if [ ! -f "$KLIPPER/klippy/klippy.py" ]; then
        printf '==> Cloning Klipper\n'
        if ! git clone --depth 1 https://github.com/Klipper3d/klipper.git "$KLIPPER" \
                >"$LOGS/klipper-clone.log" 2>&1; then
            record "Clone Klipper" FAIL "see $LOGS/klipper-clone.log"
            FAILED=$((FAILED + 1))
            tail -n 15 "$LOGS/klipper-clone.log" | sed 's/^/    /'
            return
        fi
    fi

    local venv=$WORK/klippy-env
    if [ ! -x "$venv/bin/python" ]; then
        "$PYTHON" -m venv "$venv" >"$LOGS/klippy-env.log" 2>&1 || true
    fi
    if [ ! -x "$venv/bin/python" ]; then
        record "Klipper host requirements" FAIL "cannot create a virtualenv, see $LOGS/klippy-env.log"
        FAILED=$((FAILED + 1))
        tail -n 15 "$LOGS/klippy-env.log" | sed 's/^/    /'
        return
    fi
    if "$venv/bin/python" -m pip install --quiet --upgrade pip wheel \
            >>"$LOGS/klippy-env.log" 2>&1 \
        && "$venv/bin/python" -m pip install --quiet \
            -r "$KLIPPER/scripts/klippy-requirements.txt" >>"$LOGS/klippy-env.log" 2>&1; then
        record "Klipper host requirements" PASS
    else
        record "Klipper host requirements" FAIL \
            "pip install failed, see $LOGS/klippy-env.log"
        FAILED=$((FAILED + 1))
        tail -n 15 "$LOGS/klippy-env.log" | sed 's/^/    /'
        return
    fi

    run "Build STM32 MCU dictionary" "$LOGS/klipper-build-stm32.log" \
        -- build_dict stm32f407 klipper-main.dict || return
    run "Build RP2040 MCU dictionary" "$LOGS/klipper-build-rp2040.log" \
        -- build_dict rp2040 klipper-toolhead.dict || return

    export KLIPPER_DIR=$KLIPPER
    export KLIPPER_DICT=$WORK/klipper-main.dict
    export KLIPPER_TOOLHEAD_DICT=$WORK/klipper-toolhead.dict
    run "Klipper config parser" "$LOGS/klipper-parse.log" \
        -- "$venv/bin/python" tests/test_klipper_parse.py -v
    run "Klipper klippy loader" "$LOGS/klipper-load.log" \
        -- "$venv/bin/python" tests/test_klipper_load.py -v
}

PYTHON=${PYTHON:-}
if [ -z "$PYTHON" ]; then
    for candidate in python3 python; do
        if command -v "$candidate" >/dev/null 2>&1; then
            PYTHON=$candidate
            break
        fi
    done
fi
if [ -z "$PYTHON" ]; then
    echo "No Python interpreter found; install Python 3.10 or newer." >&2
    hint_install >&2
    exit 1
fi

DISTRO=unknown
if [ -r /etc/os-release ]; then
    DISTRO=$(. /etc/os-release && printf '%s' "${PRETTY_NAME:-${NAME:-unknown}}")
fi

printf 'host:   %s\n' "$(uname -srm 2>/dev/null || echo unknown)"
printf 'distro: %s\n' "$DISTRO"
printf 'python: %s (%s)\n' "$("$PYTHON" -V 2>&1)" "$PYTHON"
printf 'work:   %s\n\n' "$WORK"

if ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "Python 3.10 or newer is required; this host has $("$PYTHON" -V 2>&1)." >&2
    exit 1
fi

run "Unit test suite" "$LOGS/tests.log" -- "$PYTHON" -m unittest discover -s tests
run "900-bundle matrix" "$LOGS/matrix.log" \
    -- "$PYTHON" generate.py --matrix --out "$WORK/out/matrix" --fail-on-errors
run "Compatibility docs" "$LOGS/compat.log" -- "$PYTHON" tools/build_compat.py --check
klipper_check

echo
echo "==================== host check ===================="
printf '%-30s %-5s %s\n' "stage" "result" "note"
printf '%s' "$SUMMARY" | while IFS='|' read -r name result note; do
    [ -n "$name" ] || continue
    printf '%-30s %-5s %s\n' "$name" "$result" "$note"
done
echo
echo "logs: $LOGS"
if [ "$FAILED" -gt 0 ]; then
    echo "FAILED: $FAILED stage(s)"
    exit 1
fi
if [ "$SKIPPED" -gt 0 ]; then
    echo "OK: every stage that could run passed ($SKIPPED skipped)"
else
    echo "OK: every stage passed"
fi
