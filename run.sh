#!/usr/bin/env bash
# RISKOPS one-command setup and launch for Kali Linux or Ubuntu.
# Usage: ./run.sh [--reset] [extra streamlit args]
#   --reset   drop and reseed the demo database before launch
#   PORT=8502 ./run.sh   start on a different port (default 8501)
set -euo pipefail

cd "$(dirname "$0")"

RESET=0
STREAMLIT_ARGS=()
for arg in "$@"; do
  case "$arg" in
    --reset) RESET=1 ;;
    *) STREAMLIT_ARGS+=("$arg") ;;
  esac
done

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Error: python3 was not found. Install it with: sudo apt install -y python3 python3-venv python3-pip" >&2
  exit 1
fi

# 1. Virtual environment -------------------------------------------------------
if [ ! -d .venv ]; then
  echo "Creating virtual environment in .venv ..."
  if ! "$PYTHON" -m venv .venv; then
    echo "Error: could not create the virtual environment." >&2
    echo "On Kali or Ubuntu run: sudo apt install -y python3-venv" >&2
    exit 1
  fi
fi
VENV_PY=".venv/bin/python"

# 2. Requirements --------------------------------------------------------------
if [ ! -f .venv/.requirements-installed ] || [ requirements.txt -nt .venv/.requirements-installed ]; then
  echo "Installing Python requirements ..."
  "$VENV_PY" -m pip install --upgrade pip >/dev/null
  "$VENV_PY" -m pip install -r requirements.txt
  touch .venv/.requirements-installed
fi

# 3. Demo database -------------------------------------------------------------
if [ "$RESET" -eq 1 ]; then
  echo "Resetting and seeding the demo database ..."
  "$VENV_PY" -m database.seed --reset
elif [ ! -f database/riskops.db ]; then
  echo "Seeding the demo database ..."
  "$VENV_PY" -m database.seed
fi

# 4. Launch --------------------------------------------------------------------
PORT="${PORT:-8501}"
echo "Starting RISKOPS at http://localhost:${PORT}"
echo "Press Ctrl+C to stop."
exec .venv/bin/streamlit run app.py --server.address 0.0.0.0 --server.port "$PORT" \
  ${STREAMLIT_ARGS[@]+"${STREAMLIT_ARGS[@]}"}
