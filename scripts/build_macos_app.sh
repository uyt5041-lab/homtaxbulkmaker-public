#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

source .venv/bin/activate

python -m pip install pyinstaller

pyinstaller \
  --noconfirm \
  --clean \
  --windowed \
  --onedir \
  --name HometaxBulkMaker \
  --collect-all streamlit \
  --copy-metadata streamlit \
  --copy-metadata altair \
  --copy-metadata pandas \
  --copy-metadata openpyxl \
  --add-data "app:app" \
  --add-data "streamlit_app.py:." \
  --add-data "resources:resources" \
  --add-data "data/converted/.gitkeep:data/converted" \
  --add-data "data/generated/.gitkeep:data/generated" \
  --add-data "data/raw_upload/.gitkeep:data/raw_upload" \
  run_desktop.py
