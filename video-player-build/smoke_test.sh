#!/bin/zsh
set -euo pipefail

exec python3 - "$@" <<'PY'
import argparse
import json
import os
import plistlib
import signal
import socket
import subprocess
import tempfile
import time
from http.client import HTTPConnection
from pathlib import Path

parser = argparse.ArgumentParser(prog="smoke_test.sh")
parser.add_argument("app", type=Path, nargs="?", default=Path("/Applications/Video Player.app"))
parser.add_argument("media", type=Path, nargs="?")
args = parser.parse_args()
media = args.media.resolve() if args.media else None
if media and not media.is_file():
    parser.error(f"Missing media file: {media}")

contents = args.app.resolve() / "Contents"
with (contents / "Info.plist").open("rb") as stream:
    info = plistlib.load(stream)
executable = contents / "MacOS" / info["CFBundleExecutable"]
version, build = info["CFBundleShortVersionString"], info["CFBundleVersion"]
host = "127.0.0.1"
with socket.socket() as probe:
    probe.bind((host, 0))
    port = probe.getsockname()[1]


def request(path, payload=None):
    connection = HTTPConnection(host, port, timeout=2)
    try:
        if payload is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
        response = connection.getresponse()
        data = json.loads(response.read())
        if response.status != 200 or data.get("ok") is False:
            raise SystemExit(f"{path} failed ({response.status}): {data}")
        return data
    finally:
        connection.close()


def wait_for(description, ready):
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SystemExit(f"Player exited with status {process.returncode} during {description}")
        try:
            state = request("/state")
        except (ConnectionError, TimeoutError):
            # A cold start can briefly drop or time out a loopback probe.
            # Only retry the read, never a playback command.
            pass
        else:
            # Another listener could have acquired the port after the probe.
            if state.get("pid") != process.pid:
                raise SystemExit("Control server does not belong to the test process")
            if ready(state):
                return state
        time.sleep(0.05)
    raise SystemExit(f"Timed out waiting for {description}")


def stop_test(signum, frame):
    raise SystemExit(128 + signum)


signal.signal(signal.SIGTERM, stop_test)
with tempfile.TemporaryDirectory(prefix="video-player-smoke-") as directory:
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", VIDEO_PLAYER_TEST_SETTINGS_DIR=directory)
    deadline = time.monotonic() + 25
    process = subprocess.Popen([executable, "--control-host", host, "--control-port", str(port)], env=env)
    try:
        state = wait_for("startup", lambda s: True)
        health = request("/health")
        if (health.get("ok") is not True or health.get("version") != version
                or state.get("version") != version or state.get("build") != build):
            raise SystemExit(f"Expected Video Player {version} ({build}) from Info.plist")
        if state["remote_mode"]:
            raise SystemExit("Remote Mode must be off during smoke tests")
        print(f"Verified Video Player {version} ({build}) on port {port}")
        if media:
            request("/mute", {"on": True})
            wait_for("mute", lambda s: s["muted"])
            request("/open", {"path": str(media)})
            wait_for("playback", lambda s: s["file"] == str(media) and s["playing"]
                     and s["duration_ms"] > 0 and s["position_ms"] > 0)
            request("/pause", {})
            paused = wait_for("pause", lambda s: not s["playing"])
            duration = paused["duration_ms"]
            target = duration // 4 if paused["position_ms"] > duration // 2 else duration * 3 // 4
            request("/seek", {"seconds": target / 1000})
            wait_for("paused seek", lambda s: not s["playing"] and abs(s["position_ms"] - target) <= 50)
            print(f"Verified playback, pause and seek to {target} ms")
            if duration >= 4000:
                request("/speed", {"rate": 0.1})
                wait_for("paused slow motion", lambda s: s["rate"] == 0.1 and not s["playing"])
                request("/play", {})
                before = wait_for("slow playback", lambda s: s["playing"] and s["position_ms"] > target + 80)
                start = time.monotonic()
                time.sleep(3)
                after = request("/state")
                elapsed = time.monotonic() - start
                measured = (after["position_ms"] - before["position_ms"]) / (1000 * elapsed)
                if not 0.06 <= measured <= 0.14:
                    raise SystemExit(f"Expected 0.1x playback, measured {measured:.3f}x")
                request("/speed", {"rate": 1})
                wait_for("normal speed", lambda s: s["rate"] == 1 and s["playing"])
                print(f"Verified 0.1x playback (measured {measured:.3f}x) and return to 1x")
    finally:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
PY
