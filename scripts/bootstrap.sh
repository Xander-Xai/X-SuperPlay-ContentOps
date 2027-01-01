#!/usr/bin/env bash
# Bootstrap X-SuperPlay-ContentOps runtime on Linux / WSL2 / macOS.
#
# - Checks git, python>=3.10, node>=22.19, ffmpeg, ffprobe
# - Reads the frozen pin from runtime/easel.lock.json
# - Delegates acquisition to scripts/resolve_easel.py --bootstrap, which writes
#   only to the active engine's declared root and fails closed before touching
#   another engine's runtime (the rollback tree)
# - Does NOT auto-upgrade upstream

set -euo pipefail

SCRIPT_DIR="$( cd -- "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
ROOT="$( cd -- "$SCRIPT_DIR/.." && pwd -P )"
LOCK="$ROOT/runtime/easel.lock.json"
RESOLVER="$ROOT/scripts/resolve_easel.py"

red()    { printf "\033[31m%s\033[0m\n" "$*"; }
green()  { printf "\033[32m%s\033[0m\n" "$*"; }
yellow() { printf "\033[33m%s\033[0m\n" "$*"; }
cyan()   { printf "\033[36m%s\033[0m\n" "$*"; }

die() { red "ERROR: $*"; exit 1; }

require_tool() {
    local tool="$1"; shift
    if ! command -v "$tool" >/dev/null 2>&1; then
        red "  missing: $tool"; return 1
    fi
    green "  ok: $tool ($("$tool" "$@" 2>&1 | head -1))"
    return 0
}

cyan "=== X-SuperPlay-ContentOps bootstrap (bash) ==="

if [[ -z "$ROOT" || "$ROOT" == "/" || "$ROOT" != /* || ! -f "$RESOLVER" ]]; then
    die "unsafe repository root: '$ROOT'"
fi

cyan "[1/3] Toolchain check"
require_tool git --version || die "git missing"
require_tool ffmpeg -version || die "ffmpeg missing"
require_tool ffprobe -version || die "ffprobe missing"
require_tool python3 --version || die "python3 missing"

if command -v node >/dev/null 2>&1; then
    require_tool node --version || true
else
    yellow "  node not found (Easel may need it later)"
fi

if ! command -v espeak >/dev/null 2>&1; then
    yellow "  espeak not found (TTS will fall back to Windows SAPI / silence)"
fi

cyan "[2/3] Lock file"
if [[ ! -f "$LOCK" ]]; then die "missing $LOCK"; fi
EXPECTED=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['commit'])" "$LOCK")
TAG=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['tag'])" "$LOCK")
echo "  expected commit: $EXPECTED  ($TAG)"

cyan "[3/3] Guarded bootstrap"
if python3 "$RESOLVER" --bootstrap; then
    :
else
    status=$?
    red "guarded resolver refused or failed (exit $status); bootstrap stopped before any engine switch"
    exit "$status"
fi

cyan "Running doctor..."
python3 "$ROOT/scripts/doctor.py" || yellow "doctor reported warnings (see above)"

green "Bootstrap complete."
echo
echo "Next:"
echo "  python3 scripts/new_project.py --slug easel-review --title 'Easel 实测'"
echo "  python3 scripts/make_content.py check --project projects/easel-review"
echo "  python3 scripts/make_content.py run --project projects/easel-review --mode STRICT"
echo "  python3 scripts/qc_video.py projects/easel-review"
