#!/bin/bash
set -euo pipefail

cd /app
git apply /solution/choice_aliases.patch

echo "Reference implementation applied."
