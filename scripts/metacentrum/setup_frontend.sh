#!/usr/bin/env bash
# One-time setup on a MetaCentrum frontend (e.g., skirit.metacentrum.cz or tarkil.metacentrum.cz).
# Prepares uv, standalone Python 3.13 + wheel cache on persistent /storage, and the eval-hub spool.
set -euo pipefail

REPO_DIR="${SF_META_REPO:-$HOME/second-foundation-quant}"
SPOOL_DIR="${SF_META_SPOOL:-$HOME/eval-hub-spool}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$HOME/uv-cache}"
export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-$HOME/uv-python}"
export PATH="$HOME/.local/bin:$PATH"

if ! command -v uv >/dev/null 2>&1; then
    echo "Installing uv into ~/.local/bin ..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi

if [[ ! -f "$REPO_DIR/pyproject.toml" ]]; then
    echo "ERROR: Repo not found at $REPO_DIR" >&2
    echo "Clone or rsync it first into $REPO_DIR" >&2
    exit 1
fi

mkdir -p "$SPOOL_DIR"/{inbox,running,outbox,bundles,baselines,market_db,logs}
chmod 700 "$SPOOL_DIR"

echo "Warming Python 3.13 and uv wheel cache from $REPO_DIR/uv.lock ..."
cd "$REPO_DIR"
uv sync --frozen

cat <<EOF

Frontend setup complete.
  Repo:   $REPO_DIR
  Spool:  $SPOOL_DIR
  Cache:  $UV_CACHE_DIR
  Python: $UV_PYTHON_INSTALL_DIR

Next steps:
  1. Copy data/ once from your workstation or VM (if not already present):
       rsync -avh --progress data/ <user>@<frontend>:$REPO_DIR/data/
  2. Save your Cloudflare tunnel URL and worker token privately (chmod 600):
       cat > "$SPOOL_DIR/worker.env" <<'ENV'
       EVAL_HUB_URL=https://<tunnel>.trycloudflare.com
       EVAL_WORKER_TOKEN=<token-from-vm>
       ENV
       chmod 600 "$SPOOL_DIR/worker.env"
  3. On the frontend (inside tmux), run the lightweight sync daemon:
       python3 "$REPO_DIR/scripts/metacentrum/frontend_sync.py"
  4. In another tmux window, request a 64-core interactive node and start the compute worker:
       qsub -I -l select=1:ncpus=64:mem=64gb:scratch_local=20gb -l walltime=08:00:00
       bash "$REPO_DIR/scripts/metacentrum/start_interactive.sh"
     (Or submit an unattended 24h batch job: qsub "$REPO_DIR/scripts/metacentrum/worker.pbs")
EOF
