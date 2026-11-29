#!/usr/bin/env bash
# Builds lambdas/.build/lifecycle.zip: the lifecycle package plus its pinned pure-Python dependencies.
# Run it before terraform plan/apply in terraform/lifecycle (the zip is not in Git).
set -euo pipefail
cd "$(dirname "$0")"
rm -rf .build && mkdir -p .build/pkg
# --no-deps: requirements.txt pins every package, so nothing unpinned slips in.
python3 -m pip install --quiet --no-deps --no-compile --target .build/pkg -r requirements.txt
cp -R src/lifecycle .build/pkg/
find .build/pkg -name __pycache__ -type d -prune -exec rm -rf {} +
# Fixed timestamps so the same source gives the same zip, and Terraform sees no change.
find .build/pkg -exec touch -t 202601010000 {} +
(cd .build/pkg && zip -q -X -r ../lifecycle.zip .)
echo "built $(pwd)/.build/lifecycle.zip"
