#!/usr/bin/env bash
# scripts/fetch-gesture-model.sh - downloads the MediaPipe hand landmarker model (Apache-2.0) for the hand gestures.
# Only needed for a build WITHOUT Docker: the Docker image fetches the same file at build time (see Dockerfile).
# The file is not committed (about 7 MB). It lands in frontend/public/models/, which Vite copies into the served build.
# The expected sha256 lives in scripts/gesture-model.sha256 (also read by the Dockerfile through its ADD line, keep both equal).
set -euo pipefail
URL="${GESTURE_MODEL_URL:-https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$ROOT/frontend/public/models"
WANT="$(tr -d '[:space:]' < "$ROOT/scripts/gesture-model.sha256")"
mkdir -p "$DIR"
curl -fL --retry 3 -o "$DIR/hand_landmarker.task.part" "$URL"
GOT="$(sha256sum "$DIR/hand_landmarker.task.part" | cut -d' ' -f1)"
if [ "$GOT" != "$WANT" ]; then
  rm -f "$DIR/hand_landmarker.task.part"
  echo "checksum mismatch: got $GOT, expected $WANT" >&2
  exit 1
fi
mv "$DIR/hand_landmarker.task.part" "$DIR/hand_landmarker.task"
echo "saved $DIR/hand_landmarker.task ($(wc -c < "$DIR/hand_landmarker.task") bytes, sha256 ok); rebuild the frontend (npm run build) to serve it"
