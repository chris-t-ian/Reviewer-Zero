#!/bin/bash
# Runs npm for frontend/ with the project-local Node in .tools/node (falls back to a system Node).
root="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$root/.tools/node/bin:$PATH"
cd "$root/frontend" && exec npm "$@"
