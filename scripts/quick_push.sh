#!/bin/bash
set -e
cd "$(dirname "$0")/.."
git add -A
git commit -m "update: $(date +%Y-%m-%d) IOMMU patches report" || true
git push origin master
