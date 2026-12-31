# Video Player Release Build

This folder contains the local release pipeline for the macOS app.

## Build

Run:

```bash
./video-player-build/package_app.sh
```

That will:

- regenerate the `.icns` app icon
- build a standalone `.app` with PyInstaller
- build and bundle the FFmpeg decoder from its pinned source, including its LGPL license and source archive
- ad-hoc sign the app for local use
- create both `.zip` and `.dmg` artifacts in `release/`
- verify the new bundle, keep the previous copy under `release/previous.*/` and install in `/Applications`

If you only want artifacts and do not want to replace the installed app:

```bash
./video-player-build/package_app.sh --skip-install
```

To install the verified build from `dist/` later, quit Video Player and run
`./video-player-build/install_app.sh`. The installer stops if the installed
app is running. To roll back, quit the app and restore the previous bundle
from the backup path printed by the installer.

The current build targets Apple silicon and macOS 13 or later. The first decoder
build requires internet access and Xcode Command Line Tools. Later builds reuse
the decoder under the ignored `ffmpeg-build/` directory.

The packaged app includes the decoder and automatically applies the Quick Keys
labels and controls when Remote Mode starts. A fresh installation starts with
Remote Mode enabled.

## Smoke Test

Run the check against the newly built app before installing it.

```bash
./video-player-build/smoke_test.sh "video-player-build/dist/Video Player.app"
```

The script uses Python 3 to start an offscreen instance with temporary settings,
Remote Mode disabled and its own loopback port. It checks the process ID and
compares the HTTP version and build with the bundle metadata. It closes only
the test instance and removes its temporary settings, even if a check fails.
Omit the app path to check the installed copy.

Pass a seekable clip at least four seconds long to check muted playback, pause,
seek and measured 0.1× playback. You can generate a silent sample with a full
FFmpeg installation.

```bash
ffmpeg -n -f lavfi -i testsrc2=size=640x360:rate=30 -t 8 -c:v libx264 /tmp/video_player_smoke.mp4
./video-player-build/smoke_test.sh "video-player-build/dist/Video Player.app" /tmp/video_player_smoke.mp4
```

## Signing

By default the script uses ad-hoc signing (`-`).

To use a real Developer ID identity instead:

```bash
export VIDEO_PLAYER_CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"
./video-player-build/package_app.sh
```

## Metadata

App version, bundle identifier, minimum macOS version, and settings identifiers
all live in:

- `video_player_metadata.py`
