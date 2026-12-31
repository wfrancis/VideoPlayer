# Video Player

[![Release](https://img.shields.io/github/v/release/wfrancis/VideoPlayer)](https://github.com/wfrancis/VideoPlayer/releases)
[![License](https://img.shields.io/github/license/wfrancis/VideoPlayer)](LICENSE)

Video Player is an open source macOS player for reviewing local video. Step through a play frame by frame, bookmark a moment, or loop a sequence while you work in another app.

<img src="assets/icon.png" alt="Video Player icon" width="180">

## Demo

![Video Player demo](assets/demo.gif)

![Video Player screenshot](assets/screenshot-main.png)

## Features

- Frame stepping with the keyboard, playback controls or Quick Keys
- Per-video bookmarks, precise timestamps and replay loops
- Smooth timeline scrubbing with `5s`, `10s`, and `30s` skip intervals
- Optional Remote Mode for one-handed replay with Xencelabs Quick Keys, even while another app has focus
- Zoom, fit, fill, and stretch crop modes
- Playback speed control from `0.1×` to `3×`
- Keyboard shortcuts for play/pause, seek, fullscreen, mute, zoom, and crop modes
- External `.srt` subtitle loading with enable/disable, delay, size, and color controls
- Resume playback memory for longer videos
- Fullscreen mode and always-on-top mini-player mode
- Drag-and-drop open
- Local HTTP control API for automation
- MCP bridge for tool-driven control

## Project Layout

- `video_player.py`: main desktop app
- `review.py`: timeline, timestamp formatting and bookmark navigation
- `video_player_metadata.py`: version, bundle, and settings metadata
- `macos_quick_keys.py` and `quick_keys_profile.py`: built-in remote controls and screen labels
- `jog_frame_cache.py`: full-resolution frames for the jog dial
- `video_player_mcp/server.py`: MCP bridge to the local HTTP API
- `video-player-build/`: icon generation, packaging, smoke tests, and release scripts

## Requirements

- macOS 13+
- Python 3.14 recommended
- Homebrew or another Python install with Qt multimedia support

Install runtime dependencies:

```bash
python3 -m pip install -r requirements.txt
```

## Run Locally

Launch the player:

```bash
python3 video_player.py
```

Open a file directly:

```bash
python3 video_player.py /absolute/path/to/video.mp4
```

Disable the local control server:

```bash
python3 video_player.py --no-control-server
```

Change the control port:

```bash
python3 video_player.py --control-port 9988
```

## Review a sequence

Open **Review** beside the timeline or right-click the video. These controls work with Remote Mode on or off.

Press **T** to watch at one-tenth speed. Press it again to restore your previous speed, or **3** for normal speed. You can also choose **0.1×** from the speed selector. Changing speed while paused keeps the current frame on screen.

The single control bar fades during playback. Move the pointer to bring it back. Use **•••** for volume, zoom, skip interval and Remote Mode.

| Key | Action |
| --- | --- |
| `A` / `D` | Pause and step one frame backward / forward |
| `Command+Shift+C` | Copy the timestamp with milliseconds |
| `B` | Bookmark the current picture |
| `Shift+N` / `N` | Jump to the previous / next bookmark, wrapping at either end |
| `I` | Set the loop start |
| `O` | Set the end and start replaying the selection |
| `R` | Stop repeating or replay the same selection again |

Hover over the timeline to see a timestamp. Click a gold tick above the track to return to a bookmark. **Review → Go to Bookmark** lists the exact times, including marks that overlap on a long video. Use **Review → Remove Bookmark** to delete one. Bookmarks are saved locally by file path and survive restarting the app. Moving or renaming a video changes its path.

The line below the timeline shows the loop range. Stepping a frame or seeking outside that range switches repeat off. **Review → Clear Loop** or opening another video clears the selection. Playback loops use the media clock, so the cut can vary slightly with playback speed and decoder timing.

## HTTP Control API

By default the app starts a local HTTP server on `127.0.0.1:9876`. The state snapshot includes `pid`, `bookmarks_ms`, `loop_start_ms`, `loop_end_ms` and `loop_enabled`.

Useful endpoints:

- `GET /health`
- `GET /state`
- `POST /play`
- `POST /pause`
- `POST /toggle`
- `POST /skip`
- `POST /seek`
- `POST /speed`
- `POST /volume`
- `POST /mute`
- `POST /zoom`
- `POST /reset_zoom`
- `POST /pip`
- `POST /view_mode`
- `POST /fullscreen`
- `POST /subtitles/open`
- `POST /subtitles/enabled`
- `POST /subtitles/delay`
- `POST /subtitles/size`
- `POST /subtitles/color`

Example:

```bash
curl -s http://127.0.0.1:9876/state
curl -s -X POST http://127.0.0.1:9876/skip \
  -H 'Content-Type: application/json' \
  -d '{"seconds": 10}'
```

## MCP Bridge

The MCP bridge lets external agent tooling control a running player instance:

```bash
python3 video_player_mcp/server.py
```

If the player is listening on a different base URL:

```bash
VIDEO_PLAYER_BASE_URL=http://127.0.0.1:9988 python3 video_player_mcp/server.py
```

## Tests

Run the offscreen tests with the runtime dependencies installed. A full FFmpeg installation on your PATH enables the playback tests, which generate their own silent clip.

```bash
python3 -m unittest discover -s tests -v
```

## Build A Standalone App

Install build dependencies:

```bash
python3 -m pip install -r requirements-build.txt
```

Package the macOS app:

```bash
./video-player-build/package_app.sh
```

That script will:

- regenerate the icon
- build a standalone `.app` with PyInstaller
- ad-hoc sign the app for local use
- produce a `.zip` and `.dmg`
- install in `/Applications` and keep the previous copy under `video-player-build/release/`. Pass `--skip-install` for a build only.

Run the smoke test after packaging:

```bash
./video-player-build/smoke_test.sh "/Applications/Video Player.app"
```

More release details live in [video-player-build/README.md](video-player-build/README.md).

## Keyboard Shortcuts

- `Space` or `K`: play/pause
- `T` toggles 0.1× slow motion and `3` returns to 1×
- `[` and `]` step through the speed presets
- `Left` / `Right` or `J` / `L`: seek by the selected skip interval
- `Shift+Left` / `Shift+Right`: seek `10s`
- `Option+Left` / `Option+Right`: seek `30s`
- `F`: fullscreen
- `M`: mute
- `Z` / `Shift+Z`: zoom in or out
- `0`: reset zoom
- `C`: cycle crop mode
- `P`: mini-player
- `,` / `.`: subtitle delay

## Xencelabs Quick Keys Remote Mode

Choose **••• → Remote Mode** to use Quick Keys while entering stats in another app. Video Player remembers whether you left Remote Mode on or off. The timeline, playback buttons, and regular keyboard shortcuts are available in either mode.

The packaged app includes the video decoder and Quick Keys setup. Drag Video Player into Applications, open it, and connect Quick Keys by USB cable or its paired wireless receiver. Remote Mode starts enabled on a new installation, and the app applies the screen labels and dial settings automatically.

A quarter turn moves 24 frames in the direction you turn. Press the center of the dial to play or pause. The bundled decoder preloads nearby frames at source resolution for smoother scrubbing, including when zoomed in. The player combines steps if the target frames are still decoding.

With the dial at the top, the controls are arranged in four rows.

| From the dial down | Left | Right |
| --- | --- | --- |
| 1 | −5s | +5s |
| 2 | Zoom Out | Zoom In |
| 3 | Pan Left | Pan Right |
| 4 | Pan Down | Pan Up |

Use the same remote and paired receiver when moving to another Mac. Video Player controls the remote while Remote Mode is enabled. Turn Remote Mode off to return it to other applications.

For another shortcut source, use the following keyboard mappings. Runs from Python source can use an installed FFmpeg for frame preloading.

   | Control | Key | Video Player action |
   | --- | --- | --- |
   | Dial counterclockwise (top field) | `F16` | Previous frame |
   | Dial clockwise (bottom field) | `F18` | Next frame |
   | Button 4 | `Shift+F19` | Skip back 5 seconds |
   | Button 8 | `Shift+F20` | Skip ahead 5 seconds |
   | Button 3 | `F19` | Zoom out |
   | Button 7 | `F20` | Zoom in |
   | Button 2 | `Shift+Option+F16` | Pan left |
   | Button 6 | `Shift+Option+F17` | Pan right |
   | Button 1 | `Shift+Option+F19` | Pan down |
   | Button 5 | `Shift+Option+F18` | Pan up |

Assign `F17` to a button on a shortcut-only device to play or pause.

## Open Source

This project is released under the [MIT License](LICENSE).
