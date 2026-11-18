#!/usr/bin/env bash
# Builds the delivery folder on the Desktop from this repository, which stays the source:
#   1 Code/        everything that builds and runs the system (no docs, doc tooling or local files)
#   2 Documents/   the Phase 1 documents (PDF + Word) and the diagrams
# Never edit the Desktop copy: change the repository and run this again. An existing pack goes to
# the Trash first. Needs LibreOffice (soffice) and a Python with python-docx (PYTHON, default: the CS2
# repository's .venv).
set -euo pipefail
cd "$(dirname "$0")/../.."
PACK="$HOME/Desktop/Innovatech CS3"
PYTHON=${PYTHON:-$HOME/projects/innovatech-cs2/.venv/bin/python}

if [ -e "$PACK" ]; then
  mv "$PACK" "$HOME/.Trash/Innovatech CS3 ($(date '+%Y-%m-%d %H.%M.%S'))"
fi
CODE="$PACK/1 Code" DOCS="$PACK/2 Documents"
mkdir -p "$CODE" "$DOCS/Diagrams"

# Code: the files git tracks or would track, minus documentation and doc tooling.
git ls-files --cached --others --exclude-standard | grep -v -E '^(docs|scripts/docs)/' |
  while IFS= read -r f; do [ -e "$f" ] && echo "$f"; done | rsync -a --files-from=- ./ "$CODE/"

# Phase 1 deliverables.
"$PYTHON" scripts/docs/build_docs.py --out "$DOCS" analysis-requirements architecture-design review-and-demo >/dev/null

# Both diagrams are drawn by scripts/docs/aws_diagrams.py and exported with draw.io.
cp docs/diagrams/architecture.png "$DOCS/Diagrams/Architecture diagram.png"
cp docs/diagrams/architecture.drawio "$DOCS/Diagrams/Architecture diagram.drawio"
cp docs/diagrams/network-aws.png "$DOCS/Diagrams/Network diagram (AWS icons).png"
cp docs/diagrams/network-aws.drawio "$DOCS/Diagrams/Network diagram (AWS icons).drawio"

echo "Built $PACK"
