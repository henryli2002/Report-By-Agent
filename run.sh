#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# Survey Report Generation Pipeline
# Usage: ./run.sh <topic_dir> [options]
#
# Examples:
#   ./run.sh topics/RAG
#   ./run.sh topics/RAG --reset
#   ./run.sh topics/RAG --model gemini-2.5-pro --thinking-budget 16384
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info()  { echo -e "${BLUE}[INFO]${NC}  $*"; }
log_ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# ---------- Load .env ----------
if [ -f .env ]; then
    set -a
    source .env
    set +a
    log_info "Loaded .env"
fi

# ---------- Argument parsing ----------
if [ $# -lt 1 ]; then
    echo "Usage: $0 <topic_dir> [--output-dir DIR] [--model MODEL] [--thinking-budget N] [--reset]"
    echo ""
    echo "  topic_dir    Path to topic directory (e.g., topics/RAG)"
    echo ""
    echo "Options:"
    echo "  --output-dir DIR       Output directory (default: from .env or ./output)"
    echo "  --model MODEL          Gemini model (default: from .env or gemini-2.5-pro)"
    echo "  --thinking-budget N    Thinking budget tokens (default: from .env or 8192)"
    echo "  --reset                Reset pipeline state, start from scratch"
    echo ""
    echo "Environment (.env):"
    echo "  GOOGLE_API_KEY         Gemini API key (required)"
    echo "  FINAL_LANGUAGE         Final report language (default: English)"
    echo "  See .env_example for all options"
    exit 1
fi

INPUT_DIR="$1"
shift

if [ ! -d "$INPUT_DIR" ]; then
    log_error "Topic directory does not exist: $INPUT_DIR"
    exit 1
fi

if [ -z "${GOOGLE_API_KEY:-}" ]; then
    log_error "GOOGLE_API_KEY not set. Export it or add to .env"
    exit 1
fi

# ---------- Environment setup ----------
if ! command -v uv &> /dev/null; then
    log_warn "uv not found, installing..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
else
    log_ok "uv found"
fi

if [ ! -d ".venv" ]; then
    log_info "Creating virtual environment (Python 3.12)..."
    uv venv .venv --python 3.12
else
    log_ok "venv found"
fi

log_info "Installing dependencies..."
uv pip sync requirements.lock --require-hashes
uv pip install --no-deps -e "."

# ---------- Pre-processing ----------
log_info "Sanitizing PDF filenames in: $INPUT_DIR"
if [ -x "$SCRIPT_DIR/scripts/sanitize_pdfs.sh" ]; then
    "$SCRIPT_DIR/scripts/sanitize_pdfs.sh" "$INPUT_DIR"
else
    log_warn "Sanitize script not found or not executable. Skipping."
fi

# ---------- Run pipeline ----------
log_ok "Environment ready"
log_info "Starting pipeline: $INPUT_DIR"
log_info "Final language: ${FINAL_LANGUAGE:-English}"
echo "=================================================="

.venv/bin/python -m report_by_agent.main "$INPUT_DIR" "$@"

EXIT_CODE=$?
if [ $EXIT_CODE -eq 0 ]; then
    TOPIC=$(basename "$INPUT_DIR")
    echo ""
    echo "=================================================="
    log_ok "Pipeline completed!"
    log_ok "Final report: output/${TOPIC}/report_final.md"
    echo "=================================================="
else
    echo ""
    log_error "Pipeline failed (exit code $EXIT_CODE)"
    log_info "Re-run the same command to resume from last checkpoint."
    exit $EXIT_CODE
fi
