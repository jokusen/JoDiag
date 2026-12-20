#!/usr/bin/env bash
# Fixed local entry point for a future allowlisted JoSystem worker.
set -euo pipefail
cd "$(dirname "$0")/.."
stamp=$(date -u +%Y%m%dT%H%M%S)-$$
exec python3 -m jodiag.local_regression --out "private/quality-runs/${stamp}-development"
