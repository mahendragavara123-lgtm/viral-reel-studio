#!/bin/sh
# Build the Hugging Face Space repo contents in $1 (default: ./hf-space-build): backend code + Space files.
# Usage: deploy/huggingface/assemble.sh [out_dir] [--with-model]
set -e
here=$(cd "$(dirname "$0")" && pwd); root=$(cd "$here/../.." && pwd)
out=${1:-$root/hf-space-build}
rm -rf "$out" && mkdir -p "$out/models"
cd "$root/backend"
cp -r app migrations alembic.ini requirements.txt "$out/"
mkdir -p "$out/motion" && cp motion/package.json motion/package-lock.json "$out/motion/"
cp "$here/Dockerfile" "$here/start.sh" "$here/README.md" "$out/"
[ "$2" = "--with-model" ] && [ -d models/whisper-small ] && cp -r models/whisper-small "$out/models/"
touch "$out/models/.keep"
find "$out" -name __pycache__ -prune -exec rm -rf {} +
printf '.git\n' > "$out/.dockerignore"
echo "assembled: $out"
