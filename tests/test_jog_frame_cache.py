"""Headless regression tests using real Qt video buffers and no remote hardware."""

import sys
import threading
import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import QSize
from PyQt6.QtMultimedia import QVideoFrame, QVideoFrameFormat

from jog_frame_cache import JogFrameCache


NV12 = QVideoFrameFormat.PixelFormat.Format_NV12
YUV420P = QVideoFrameFormat.PixelFormat.Format_YUV420P
SPAN = 40_000


def reference(index, width=32, fmt=NV12):
    frame = QVideoFrame(QVideoFrameFormat(QSize(width, 8), fmt))
    frame.setStartTime(index * SPAN)
    frame.setEndTime((index + 1) * SPAN)
    return frame


class JogFrameCacheTests(unittest.TestCase):
    def setUp(self):
        self.cache = JogFrameCache()
        # Hold work in the queue so tests can control when a decode finishes.
        self.cache._ffmpeg = "ffmpeg"
        self.cache._worker = object()

    def request(self, frame, direction=0):
        self.cache.request("/movie.mp4", frame, 60_000, direction)

    def test_step_copies_packed_and_padded_planes(self):
        for fmt in (NV12, YUV420P):
            for width in (32, 34):
                with self.subTest(format=fmt, width=width):
                    frame = reference(0, width, fmt)
                    self.request(frame)
                    pixels = bytes(i % 251 for i in range(width * 8 * 3 // 2))
                    self.cache._store_frame(0, SPAN, bytes(len(pixels)))
                    self.cache._store_frame(SPAN, SPAN, pixels)
                    result = self.cache.step(frame, 1)
                    self.assertEqual((result.startTime(), result.endTime()), (SPAN, SPAN * 2))
                    self.assertTrue(result.map(QVideoFrame.MapMode.ReadOnly))
                    try:
                        actual = bytearray()
                        for plane in range(result.planeCount()):
                            data = result.bits(plane).asstring(result.mappedBytes(plane))
                            stride = result.bytesPerLine(plane)
                            cols = width // 2 if plane and fmt == YUV420P else width
                            for row in range(4 if plane else 8):
                                actual.extend(data[row * stride:row * stride + cols])
                        self.assertEqual(actual, pixels)
                    finally:
                        result.unmap()

    def test_distant_seek_stops_obsolete_decoder_and_keeps_latest_target(self):
        self.request(reference(50))
        self.cache._active = self.cache._pending
        self.cache._process = Mock()
        generation = self.cache._generation
        self.request(reference(500))
        self.request(reference(800))
        self.cache._process.kill.assert_called_once()
        self.assertNotEqual(self.cache._generation, generation)
        self.assertLessEqual(self.cache._pending.start, 800 * SPAN)
        self.assertGreater(self.cache._pending.end, 800 * SPAN)

    def test_return_to_cached_position_discards_obsolete_queue(self):
        self.request(reference(50))
        for index in range(26, 74):
            self.cache._store_frame(index * SPAN, SPAN, b"")
        self.request(reference(600))
        self.assertIsNotNone(self.cache._pending)
        self.request(reference(50))
        self.assertIsNone(self.cache._pending)

    def test_clear_during_decoder_startup(self):
        started, resume = threading.Event(), threading.Event()
        process = Mock()

        def spawn(*args, **kwargs):
            started.set()
            resume.wait(3)
            return process

        self.cache._worker = None
        with patch("jog_frame_cache.subprocess.Popen", side_effect=spawn):
            self.request(reference(50))
            worker = self.cache._worker
            try:
                self.assertTrue(started.wait(2))
                self.cache.clear()
            finally:
                resume.set()
                worker.join(2)
        self.assertFalse(worker.is_alive())
        process.kill.assert_called_once()
        process.communicate.assert_called_once()
        self.assertIsNone(self.cache._process)
        self.assertIsNone(self.cache._pending)

    def test_unknown_timestamp_does_not_match_frame_zero(self):
        frame = reference(0)
        self.request(frame)
        self.cache._store_frame(0, SPAN, b"")
        frame.setStartTime(-1)
        self.assertFalse(self.cache.contains(frame))

    def test_gap_needs_prefetch_and_cannot_be_stepped_across(self):
        self.request(reference(50))
        for index in (*range(26, 51), *range(90, 113)):
            self.cache._store_frame(index * SPAN, SPAN, b"")
        self.cache._pending = None
        self.request(reference(50), direction=1)
        self.assertIsNotNone(self.cache._pending)
        self.assertIsNone(self.cache.step(reference(50), 1))
        self.assertIsNone(self.cache.step(reference(91), -2))

    def test_empty_decode_only_suppresses_retries_for_that_range(self):
        self.request(reference(500))
        window, self.cache._pending = self.cache._pending, None
        self.cache._last_attempt = window
        self.cache._decode(
            self.cache._generation, [sys.executable, "-c", "pass"],
            window, self.cache._frame_bytes, (32, 8),
        )
        self.cache._worker = object()
        self.request(reference(502))
        self.assertIsNone(self.cache._pending)
        self.request(reference(10))
        self.assertIsNotNone(self.cache._pending)
