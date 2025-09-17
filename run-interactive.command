#!/bin/zsh
# Double-clickable macOS script to run the interactive app
cd "$(dirname "$0")"
if [ -d .venv ]; then
  source .venv/bin/activate
else
  python3 -m venv .venv || exit 1
  source .venv/bin/activate
  pip install -r requirements.txt || exit 1
fi
python cli.py --interactive --snapshot movies_snapshot.json
