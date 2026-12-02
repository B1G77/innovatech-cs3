#!/usr/bin/env bash
# Builds the delivery folder on the Desktop from this repository, which stays the source:
#   0 Start here.pdf   what is where, mapped to the Canvas deliverables
#   1 Code/            everything that builds and runs the system (no docs, doc tooling or local files)
#   2 Documents/       the deliverables (PDF, with Word copies in Word/) and the diagrams
#   3 Evidence/        the raw test output that the test plan and the reports point to
#   4 Git repository/  the exported repository with its full history (git bundle)
#   5 Portfolio/       the Portflow evidence per learning outcome and the collection description
# Never edit the Desktop copy: change the repository and run this again. An existing pack goes to
# the Trash first. Needs LibreOffice (soffice) and a Python with python-docx (PYTHON, default: the CS2
# repository's .venv). The reflection is added only once docs/reflection.md has text under its headings.
set -euo pipefail
cd "$(dirname "$0")/../.."
PACK="$HOME/Desktop/Innovatech CS3"
PYTHON=${PYTHON:-$HOME/projects/innovatech-cs2/.venv/bin/python}

if [ -e "$PACK" ]; then
  mv "$PACK" "$HOME/.Trash/Innovatech CS3 ($(date '+%Y-%m-%d %H.%M.%S'))"
fi
CODE="$PACK/1 Code" DOCS="$PACK/2 Documents" EVID="$PACK/3 Evidence" GIT="$PACK/4 Git repository"
PORT="$PACK/5 Portfolio"
mkdir -p "$CODE" "$DOCS/Diagrams" "$EVID" "$GIT" "$PORT"

# Code: the files git tracks or would track, minus documentation and doc tooling.
git ls-files --cached --others --exclude-standard | grep -v -E '^(docs|scripts/docs)/' |
  while IFS= read -r f; do [ -e "$f" ] && echo "$f"; done | rsync -a --files-from=- ./ "$CODE/"

# Deliverables, in Canvas order (names in scripts/docs/build_docs.py).
names=(analysis-requirements architecture-design parts/automation parts/identity parts/iam
  parts/edge-and-desktop parts/api parts/logging parts/monitoring test-plan
  security-implementation-report runbooks cost-report licensing ai-usage-log)
if grep -v -E '^(#|---|title:|author:|date:|\s*$)' docs/reflection.md | grep -q .; then
  names+=(reflection)
fi
"$PYTHON" scripts/docs/build_docs.py --out "$DOCS" "${names[@]}" >/dev/null

# Portflow: the six learning-outcome documents and the collection description (also as text to paste).
"$PYTHON" scripts/docs/build_docs.py --out "$PORT" portfolio/LO1-interoperability portfolio/LO2-securing \
  portfolio/LO3-automation portfolio/LO4-manage-and-control portfolio/LO5-professional-standard \
  portfolio/LO6-personal-leadership portfolio/collection-description >/dev/null
cp docs/portfolio/collection-description.md "$PORT/CS3 - Collection description.txt"

# The start page sits at the top of the pack, as a PDF only.
tmp=$(mktemp -d)
"$PYTHON" scripts/docs/build_docs.py --out "$tmp" start-here >/dev/null
mv "$tmp/0 Start here.pdf" "$PACK/"
rm -rf "$tmp"

# Both diagrams are drawn by scripts/docs/aws_diagrams.py and exported with draw.io.
cp docs/diagrams/architecture.png "$DOCS/Diagrams/Architecture diagram.png"
cp docs/diagrams/architecture.drawio "$DOCS/Diagrams/Architecture diagram.drawio"
cp docs/diagrams/network-aws.png "$DOCS/Diagrams/Network diagram (AWS icons).png"
cp docs/diagrams/network-aws.drawio "$DOCS/Diagrams/Network diagram (AWS icons).drawio"

# Evidence: the test session of 29 and 30 November and the sandbox probes of 11 and 16 November.
cp -R docs/evidence/2026-11-29-session "$EVID/29-30 Nov (test session)"
cp -R docs/evidence/raw "$EVID/11-16 Nov (sandbox probes)"

# Git export: every commit of the current branch. "git clone <bundle> innovatech-cs3" restores it.
git bundle create "$GIT/innovatech-cs3.bundle" HEAD "$(git branch --show-current)" 2>/dev/null
git bundle verify "$GIT/innovatech-cs3.bundle" >/dev/null 2>&1
git log -1 --format='Exported %cd from commit %H (%s).%n%nRestore: git clone innovatech-cs3.bundle innovatech-cs3' \
  --date=format:'%d %B %Y %H:%M' > "$GIT/README.txt"

echo "Built $PACK"
