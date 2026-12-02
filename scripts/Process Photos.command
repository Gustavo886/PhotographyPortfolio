#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
python3 "$SCRIPT_DIR/process_photos.py" --gui

echo ""
read -n 1 -s -r -p "Press any key to close..."
echo ""
