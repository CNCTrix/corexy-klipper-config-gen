#!/usr/bin/env bash
# Run the project's checks on this Linux host, on real hardware instead of a
# CI runner: unit suite, the 900-bundle matrix, the compatibility docs, then
# Klipper's own config parser and klippy loader with hand-built MCU
# dictionaries. Prints one PASS/FAIL/SKIP line per stage and exits non-zero if
# a stage fails.
#
#   bash tools/host_check.sh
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

# GitHub job logs need admin rights, but annotations are public, so a failed
# stage reports the end of its log as an annotation when run in Actions.
annotate() { # annotate <level> <text>
    [ "${GITHUB_ACTIONS:-}" = "true" ] || return 0
    printf '::%s::%s\n' "$1" "$(printf '%s' "$2" | tr '\n' ' ' | tr -s ' ' | cut -c1-1800)"
}

fail() { # fail <stage> <note> <log>
    record "$1" FAIL "$2"
    FAILED=$((FAILED + 1))
    if [ -n "${3:-}" ] && [ -f "$3" ]; then
        tail -n 25 "$3" | sed 's/^/    /'
        annotate error "$1 failed: $2. $(tail -n 40 "$3")"
    else
        annotate error "$1 failed: $2"
    fi
}

run() { # run <stage> <log> -- <command...>
    local name=$1 log=$2
    shift 2
    [ "${1:-}" = "--" ] && shift
    local start=$SECONDS
    printf '==> %s\n' "$name"
    if "$@" >"$log" 2>&1; then
        record "$name" PASS "$((SECONDS - start))s"
        return 0
    else
        local rc=$?
    fi
    fail "$name" "exit $rc, see $log" "$log"
    return "$rc"
}

skip() { # skip <stage> <note> <hint>
    record "$1" SKIP "$2"
    SKIPPED=$((SKIPPED + 1))
    annotate warning "$1 skipped: $2"
    if [ -n "${3:-}" ]; then
        printf '%s\n' "$3" | sed 's/^/    /'
    fi
}

hint_install() {
    cat <<'EOF'
Debian/Ubuntu: sudo apt install git build-essential gcc-arm-none-eabi binutils-arm-none-eabi libnewlib-arm-none-eabi python3-venv python3-dev libffi-dev
Fedora:        sudo dnf install git make gcc arm-none-eabi-gcc arm-none-eabi-newlib libffi-devel python3-devel
Arch:          sudo pacman -S git base-devel arm-none-eabi-gcc arm-none-eabi-newlib python-virtualenv
EOF
}

build_dict() { # build_dict <config> <output-name>
    local config="test/configs/$1.config"
    if [ ! -f "$KLIPPER/$config" ]; then
        echo "no $config in $KLIPPER" >&2
        return 1
    fi
    ( cd "$KLIPPER" \
        && cp "$config" .config \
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
        skip "Klipper parser + loader" "missing$missing" "$(hint_install)"
        return
    fi

    KLIPPER=${KLIPPER_DIR:-$WORK/klipper}
    if [ ! -f "$KLIPPER/klippy/klippy.py" ]; then
        printf '==> Cloning Klipper\n'
        if ! git clone --depth 1 https://github.com/Klipper3d/klipper.git "$KLIPPER" \
                >"$LOGS/klipper-clone.log" 2>&1; then
            fail "Clone Klipper" "see $LOGS/klipper-clone.log" "$LOGS/klipper-clone.log"
            return
        fi
        record "Clone Klipper" PASS
    fi

    local venv=$WORK/klippy-env venv_python=$WORK/klippy-env/bin/python
    if [ ! -x "$venv_python" ] && [ -x "$venv/Scripts/python.exe" ]; then
        venv_python=$venv/Scripts/python.exe
    fi
    if [ ! -x "$venv_python" ]; then
        "$PYTHON" -m venv "$venv" >"$LOGS/klippy-env.log" 2>&1 || true
        if [ -x "$venv/Scripts/python.exe" ]; then
            venv_python=$venv/Scripts/python.exe
        fi
    fi
    if [ ! -x "$venv_python" ]; then
        fail "Klipper host requirements" \
            "cannot create a virtualenv, see $LOGS/klippy-env.log" "$LOGS/klippy-env.log"
        return
    fi
    if "$venv_python" -m pip install --quiet --upgrade pip wheel \
            >>"$LOGS/klippy-env.log" 2>&1 \
        && "$venv_python" -m pip install --quiet \
            -r "$KLIPPER/scripts/klippy-requirements.txt" >>"$LOGS/klippy-env.log" 2>&1; then
        record "Klipper host requirements" PASS
    else
        fail "Klipper host requirements" \
            "pip install failed, see $LOGS/klippy-env.log" "$LOGS/klippy-env.log"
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
        -- "$venv_python" tests/test_klipper_parse.py -v
    run "Klipper klippy loader" "$LOGS/klipper-load.log" \
        -- "$venv_python" tests/test_klipper_load.py -v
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
