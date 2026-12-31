#!/bin/zsh
# Install a verified build without terminating an active playback session.
set -euo pipefail

BUILD_ROOT="${0:A:h}"
SOURCE="$BUILD_ROOT/dist/Video Player.app"
DEST="/Applications/Video Player.app"

verify_app() {
  [[ "$(/usr/bin/plutil -extract CFBundleIdentifier raw "$1/Contents/Info.plist")" == local.videoplayer ]] || {
    echo "Unexpected application at $1" >&2
    exit 1
  }
  /usr/bin/codesign --verify --deep --strict "$1"
}

verify_app "$SOURCE"
if [[ -e "$DEST" ]]; then
  verify_app "$DEST"
  if /usr/bin/pgrep -f '^/Applications/Video Player\.app/Contents/MacOS/Video Player( |$)' >/dev/null; then
    echo "Quit Video Player first, then run $0 again." >&2
    exit 1
  fi
fi

# Stage the complete bundle before moving the existing one, and keep the
# original in the ignored release folder for easy rollback.
STAGE="$(/usr/bin/mktemp -d /Applications/.VideoPlayer.XXXXXXXX)"
/usr/bin/ditto "$SOURCE" "$STAGE/Video Player.app"
verify_app "$STAGE/Video Player.app"
if [[ -e "$DEST" ]]; then
  /bin/mkdir -p "$BUILD_ROOT/release"
  BACKUP="$(/usr/bin/mktemp -d "$BUILD_ROOT/release/previous.XXXXXXXX")"
  /bin/mv "$DEST" "$BACKUP/"
  echo "Previous app: $BACKUP/Video Player.app"
fi
if ! /bin/mv "$STAGE/Video Player.app" "$DEST"; then
  if [[ -n "${BACKUP:-}" && ! -e "$DEST" ]]; then
    /bin/mv "$BACKUP/Video Player.app" "$DEST"
  fi
  exit 1
fi
/bin/rmdir "$STAGE"
verify_app "$DEST"
echo "Verified $DEST"
