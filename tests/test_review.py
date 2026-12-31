"""Offscreen playback checks. Settings, clipboard and media are test-local."""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_FFMPEG_DECODING_HW_DEVICE_TYPES"] = ","

from PyQt6.QtCore import QPoint, QSettings, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from review import adjacent_bookmark, format_ms, load_bookmarks
from video_player import ControlHandler, ControlServer, Player, VideoApp


class ReviewTests(unittest.TestCase):
    def test_control_server_never_waits_for_reverse_dns(self):
        with ControlServer(("127.0.0.1", 9876), ControlHandler, bind_and_activate=False) as server:
            with patch("socketserver.TCPServer.server_bind") as bind, patch("socket.getfqdn") as dns:
                server.server_bind()
                bind.assert_called_once_with(server)
                dns.assert_not_called()
                self.assertEqual((server.server_name, server.server_port), ("127.0.0.1", 9876))

    def test_timestamp_and_hour_boundary(self):
        self.assertEqual(format_ms(3_599_999, precise=True), "59:59.999")
        self.assertEqual(format_ms(3_600_001, precise=True), "1:00:00.001")
        self.assertEqual(format_ms(3_600_001), "1:00:00")

    def test_saved_marks_ignore_stale_or_invalid_values(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = QSettings(str(Path(directory) / "test.ini"), QSettings.Format.IniFormat)
            for raw in ("broken", "null", "[null, false]", "{}"):
                settings.setValue("marks", raw)
                self.assertEqual(load_bookmarks(settings, "marks", 500), [])
            settings.setValue("marks", '[100, -1, 500, 100, 0, 25, "2"]')
            self.assertEqual(load_bookmarks(settings, "marks", 500), [0, 25, 100])

    def test_bookmark_boundaries(self):
        self.assertIsNone(adjacent_bookmark([], 0, 1))
        self.assertEqual(adjacent_bookmark([50], 99, 1), 50)
        self.assertEqual(adjacent_bookmark([0, 10, 20], 20, 1), 0)
        self.assertEqual(adjacent_bookmark([0, 10, 20], 0, -1), 20)
        self.assertEqual(adjacent_bookmark([0, 10, 20], 10, -1), 0)


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        VideoApp._apply_theme(cls.app)
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.media = Path(cls.temp.name) / "sample.mp4"
        if shutil.which("ffmpeg"):
            subprocess.run([
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                "testsrc2=size=320x180:rate=30000/1001:duration=8",
                "-an", "-c:v", "mpeg4", str(cls.media),
            ], check=True, timeout=15)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch("video_player.TEST_SETTINGS_DIR", tmp.name))
        self.w = Player(control_host=None, control_port=None, control_server_enabled=False)
        self.addCleanup(self.w.close)
        self.w.show()
        QTest.qWait(30)

    def wait_until(self, predicate, timeout=3):
        deadline = time.monotonic() + timeout
        while not predicate():
            if time.monotonic() > deadline:
                self.fail(f"Timed out. Player state {self.w.get_state_snapshot()}")
            QTest.qWait(10)

    def open_paused(self, path=None):
        if not self.media.exists():
            self.skipTest("Playback checks need FFmpeg to generate a clip")
        self.w.open_file(str(path or self.media))
        self.wait_until(lambda: self.w.player.position() > 0 and self.w.player.isSeekable())
        self.w.player.pause()
        self.wait_until(lambda: self.w._add_mark_act.isEnabled())

    def test_double_click_does_not_toggle_playback(self):
        clicks = []
        self.w.view.clicked.connect(lambda: clicks.append("single"))
        self.w.view.double_clicked.connect(lambda: clicks.append("double"))
        view = self.w.view.viewport()
        QTest.mouseClick(view, Qt.MouseButton.LeftButton)
        QTest.mouseDClick(view, Qt.MouseButton.LeftButton)
        QTest.mouseRelease(view, Qt.MouseButton.LeftButton)
        QTest.qWait(self.app.doubleClickInterval() + 80)
        self.assertEqual(clicks, ["double"])

    def test_mini_mode_and_restore(self):
        self.assertGreater(self.w.slider.width(), 400)
        # Qt clamps geometry to the virtual screen (800 px wide on offscreen).
        self.w.resize(760, 500)
        old_size = self.w.size()
        self.w.set_pip_mode(True)
        QTest.qWait(30)
        self.assertEqual((self.w.width(), self.w.height()), (540, 304))
        self.assertTrue(self.w.play_btn.isVisible())
        self.assertTrue(self.w.speed_combo.isVisible())
        self.assertFalse(self.w.more_btn.isVisible())
        self.assertFalse(self.w.transport_shell.isVisible())
        self.w.exit_mini_btn.click()
        self.assertEqual(self.w.size(), old_size)
        self.assertTrue(self.w.more_btn.isVisible())
        self.assertTrue(self.w.frame_fwd_btn.isVisible())
        self.w.set_pip_mode(True)
        self.w.close()
        self.assertEqual(self.w.settings.value("window_geometry"), self.w._pip_restore_geometry)

    def test_one_row_and_secondary_controls(self):
        w = self.w
        w._on_duration(4_212_795)
        w._update_time(2_391_171, 4_212_795)
        w.skip_combo.setCurrentIndex(2)
        for width in (720, 850, 1180):
            w.resize(width, 500)
            QTest.qWait(30)
            self.assertLessEqual(w.bottom_panel.height(), 56)
            self.assertGreater(w.slider.width(), 100)
            self.assertTrue(w.timeline_shell.rect().contains(w.more_btn.geometry()))
            self.assertEqual(w.play_btn.geometry().center().y(), w.slider.geometry().center().y())
        menu = w.more_btn.menu()
        menu.popup(w.more_btn.mapToGlobal(QPoint(0, 0)))
        self.wait_until(w.volume_slider.isVisible)
        w.zoom_in_btn.click()
        self.assertGreater(w.user_zoom, 1)
        w.mute_btn.click()
        self.assertTrue(w.audio.isMuted())
        w.skip_combo.setCurrentIndex(1)
        self.assertEqual(w.back_btn.text(), "-10s")
        menu.hide()
        self.assertFalse(w.transport_shell.isVisible())

    def test_windowed_auto_hide_protects_drag_and_pause(self):
        self.open_paused()
        w = self.w
        w.player.play()
        self.wait_until(lambda: w.get_state_snapshot()["playing"])
        QTest.mouseMove(w.view.viewport(), QPoint(90, 80))
        self.assertTrue(w.overlay_timer.isActive())
        w.slider.setSliderDown(True)
        w._auto_hide_overlay()
        self.assertTrue(w._overlay_visible)
        w.slider.setSliderDown(False)
        w._auto_hide_overlay()
        self.assertFalse(w._overlay_visible)
        w._on_pointer_activity()
        self.assertTrue(w._overlay_visible)
        w.player.pause()
        w._auto_hide_overlay()
        self.assertTrue(w._overlay_visible)

    def test_slow_motion_shortcut_and_presets(self):
        self.open_paused()
        w = self.w
        w.speed_combo.setCurrentIndex(w.speed_combo.findData(0.25))
        QTest.keyClick(w, Qt.Key.Key_T)
        self.assertTrue(w._slow_motion_act.isChecked())
        self.assertEqual(w.speed_combo.currentData(), 0.1)
        self.assertAlmostEqual(w.player.playbackRate(), 0.1)
        self.assertFalse(w.get_state_snapshot()["playing"])
        QTest.keyClick(w, Qt.Key.Key_T)
        self.assertEqual(w.speed_combo.currentData(), 0.25)
        QTest.keyClick(w, Qt.Key.Key_BracketLeft)
        self.assertEqual(w.speed_combo.currentData(), 0.1)
        QTest.keyClick(w, Qt.Key.Key_BracketRight)
        self.assertEqual(w.speed_combo.currentData(), 0.25)
        w.speed_combo.setCurrentIndex(0)
        self.assertAlmostEqual(w.player.playbackRate(), 0.1)
        QTest.keyClick(w, Qt.Key.Key_3)
        self.assertEqual(w.speed_combo.currentData(), 1)
        self.assertFalse(w._slow_motion_act.isChecked())

    def test_control_speed_and_realtime_progress(self):
        self.open_paused()
        w = self.w
        w._handle_control("speed", 0.01)
        self.assertEqual(w.get_state_snapshot()["rate"], 0.1)
        w._handle_control("speed", 0.6)
        self.assertEqual(w.speed_combo.placeholderText(), "0.6×")
        w._handle_control("speed", 0.1)
        self.assertEqual(w.speed_combo.currentData(), 0.1)
        w.player.play()
        self.wait_until(lambda: w.player.position() > 250)
        self.assertIn(".", w.time_label.text().split()[0])
        start = time.monotonic()
        before = w.player.position()
        QTest.qWait(1600)
        elapsed = time.monotonic() - start
        progress = (w.player.position() - before) / 1000
        self.assertAlmostEqual(progress / elapsed, 0.1, delta=0.04)
        w._slow_motion_act.trigger()
        self.assertAlmostEqual(w.player.playbackRate(), 0.6)
        self.assertTrue(w.get_state_snapshot()["playing"])

    def test_review_shortcuts_and_exact_frame_order(self):
        self.open_paused()
        w = self.w
        self.assertFalse(w.get_state_snapshot()["remote_mode"])
        w._seek_to(3000)
        sink = w.video_item.videoSink()
        self.wait_until(lambda: sink.videoFrame().startTime() == 2_969_633)
        QTest.keyClick(w, Qt.Key.Key_D)
        self.wait_until(lambda: sink.videoFrame().startTime() == 3_003_000)
        QTest.keyClick(w, Qt.Key.Key_A)
        self.wait_until(lambda: sink.videoFrame().startTime() == 2_969_633)
        self.assertFalse(w.get_state_snapshot()["playing"])
        QTest.keyClick(w, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(self.app.clipboard().text(), w.time_label.text().split()[0])
        self.assertIn(".", self.app.clipboard().text())
        w.frame_fwd_btn.click()
        self.wait_until(lambda: sink.videoFrame().startTime() == 3_003_000)

    def test_bookmarks_and_loop_are_scoped_to_media(self):
        self.open_paused()
        w = self.w
        for stamp in (3800, 1200, 1200):
            w._seek_to(stamp)
            QTest.keyClick(w, Qt.Key.Key_B)
        self.assertEqual(w.bookmarks, [1200, 3800])
        QTest.keyClick(w, Qt.Key.Key_N)
        self.assertEqual(w.player.position(), 3800)
        QTest.keyClick(w, Qt.Key.Key_N, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(w.player.position(), 1200)
        QTest.keyClick(w, Qt.Key.Key_I)
        QTest.mouseClick(w.slider, Qt.MouseButton.LeftButton, pos=QPoint(w.slider._x(3800), 4))
        self.assertEqual(w.player.position(), 3800)
        second = self.media.with_name("another.mp4")
        shutil.copyfile(self.media, second)
        self.open_paused(second)
        self.assertEqual(w.bookmarks, [])
        self.assertIsNone(w._loop_start)
        self.open_paused()
        self.assertEqual(w.get_state_snapshot()["bookmarks_ms"], [1200, 3800])
        w._remove_bookmark(1200)
        self.open_paused()
        self.assertEqual(w.slider.marks, (3800,))

    def test_bookmark_replays_the_picture_shown_on_pause(self):
        self.open_paused()
        w = self.w
        w.player.play()
        QTest.qWait(275)
        w.player.pause()
        QTest.qWait(60)
        sink = w.video_item.videoSink()
        frame = sink.videoFrame()
        QTest.keyClick(w, Qt.Key.Key_B)
        mark = w.bookmarks[0]
        self.assertLessEqual(frame.startTime(), mark * 1000)
        self.assertLess(mark * 1000, frame.endTime())
        self.assertEqual(w.get_state_snapshot()["position_ms"], mark)
        w._seek_to(5100)
        self.wait_until(lambda: sink.videoFrame().startTime() > 5_000_000)
        QTest.keyClick(w, Qt.Key.Key_N)
        self.wait_until(lambda: sink.videoFrame().startTime() == frame.startTime())

    def test_cached_remote_position_precedes_player_clock(self):
        self.open_paused()
        w = self.w
        w._remote_cached_position = 5510
        QTest.keyClick(w, Qt.Key.Key_B)
        self.assertEqual(w.bookmarks, [5510])
        w.skip(-1000)
        self.assertEqual(w.player.position(), 4510)
        self.assertIsNone(w._remote_cached_position)

    def test_resume_clears_paused_cache(self):
        self.open_paused()
        w = self.w
        if w._remote_cache is None:
            self.skipTest("Frame cache is macOS only")
        with patch.object(w._remote_cache, "clear") as clear:
            w.toggle_play()
            self.wait_until(lambda: w.get_state_snapshot()["playing"])
            clear.assert_called_once()
        self.assertIsNone(w._paused_frame_ms)

    def test_loop_rewinds_and_yields_to_user_seek(self):
        self.open_paused()
        w = self.w
        w._seek_to(2500)
        QTest.keyClick(w, Qt.Key.Key_I)
        w._seek_to(2000)
        QTest.keyClick(w, Qt.Key.Key_O)
        self.assertIsNone(w._loop_end)
        w._seek_to(2850)
        seen = []
        w.player.positionChanged.connect(seen.append)
        QTest.keyClick(w, Qt.Key.Key_O)
        self.wait_until(lambda: seen.count(2500) >= 3)
        self.assertTrue(w._loop_enabled)
        QTest.keyClick(w, Qt.Key.Key_R)
        self.assertFalse(w._loop_enabled)
        QTest.keyClick(w, Qt.Key.Key_R)
        self.assertTrue(w._loop_enabled)
        w.skip(3000)
        self.assertFalse(w._loop_enabled)
        self.assertGreater(w.player.position(), 5000)

    def test_timeline_can_drag_across_entire_range(self):
        self.open_paused()
        s = self.w.slider
        QTest.mousePress(s, Qt.MouseButton.LeftButton, pos=QPoint(1, 10))
        self.assertTrue(s.isSliderDown())
        self.assertEqual(self.w.player.position(), 0)
        QTest.mouseMove(s, QPoint(s.width() // 2, 10))
        self.assertAlmostEqual(self.w.player.position(), s.maximum() // 2, delta=20)
        QTest.mouseRelease(s, Qt.MouseButton.LeftButton, pos=QPoint(s.width() - 1, 10))
        self.assertFalse(s.isSliderDown())
        self.assertEqual(self.w.player.position(), s.maximum())

    def test_drag_from_bookmarked_playhead(self):
        self.open_paused()
        w = self.w
        w._seek_to(2400)
        QTest.keyClick(w, Qt.Key.Key_B)
        s = w.slider
        QTest.mousePress(s, Qt.MouseButton.LeftButton, pos=QPoint(s._x(2400), s.height() // 2))
        self.assertTrue(s.isSliderDown())
        QTest.mouseRelease(s, Qt.MouseButton.LeftButton, pos=QPoint(s._x(5000), s.height() // 2))
        self.assertAlmostEqual(w.player.position(), 5000, delta=20)
