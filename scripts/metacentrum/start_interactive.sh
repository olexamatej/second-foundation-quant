#!/usr/bin/env bash
# Run this INSIDE an allocated MetaCentrum interactive job:
#   qsub -I -l select=1:ncpus=64:mem=64gb:scratch_local=20gb -l walltime=08:00:00
set -euo pipefail

test -n "${SCRATCHDIR:-}" || { echo "ERROR: SCRATCHDIR is not set (are you on a compute node?)." >&2; exit 1; }
# Only wipe scratch on PBS TERM so Ctrl+C + restart reuses the warm .venv in <1s.
trap 'clean_scratch' TERM

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_FROM_SCRIPT="$(cd "$SCRIPT_DIR/../.." && pwd)"
STORAGE_HOME="$(dirname "$REPO_FROM_SCRIPT")"

export SF_META_REPO="${SF_META_REPO:-$REPO_FROM_SCRIPT}"
export SF_META_SPOOL="${SF_META_SPOOL:-$STORAGE_HOME/eval-hub-spool}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$STORAGE_HOME/uv-cache}"
export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-$STORAGE_HOME/uv-python}"
export PATH="$STORAGE_HOME/.local/bin:$HOME/.local/bin:$PATH"
export TMPDIR="$SCRATCHDIR"
export SF_WORKER_MODE="interactive"

exec python3 "$SF_META_REPO/scripts/metacentrum/compute_worker.py" \
    --spool "$SF_META_SPOOL" \
    --repo "$SF_META_REPO" \
    --scratch "$SCRATCHDIR" \
    --threads-per-job "${SF_THREADS_PER_JOB:-4}" \
    "$@"
