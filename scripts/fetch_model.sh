#!/usr/bin/env bash
# Downloads the embedding model (~450 MB). Run once after cloning.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/models"
mkdir -p "$DIR"
REPO="https://huggingface.co/intfloat/multilingual-e5-small/resolve/main"
[ -f "$DIR/e5_small.onnx" ]     || curl -fL --progress-bar -o "$DIR/e5_small.onnx" "$REPO/onnx/model.onnx"
[ -f "$DIR/e5_tokenizer.json" ] || curl -fL --progress-bar -o "$DIR/e5_tokenizer.json" "$REPO/tokenizer.json"
echo "model ready in $DIR"
