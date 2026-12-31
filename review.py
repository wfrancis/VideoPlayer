"""Timeline and local playback marks for film review."""

import json
from bisect import bisect_left, bisect_right

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QSlider, QStyle, QStyleOptionSlider, QToolTip


def format_ms(ms, *, precise=False):
    total_seconds, fraction = divmod(max(0, int(ms)), 1000)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    clock = f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"
    return f"{clock}.{fraction:03d}" if precise else clock


def load_bookmarks(settings, key, duration):
    try:
        marks = json.loads(settings.value(key, "[]"))
    except (ValueError, TypeError, RecursionError):
        return []
    if not isinstance(marks, list):
        return []
    return sorted({ms for ms in marks if type(ms) is int and 0 <= ms < duration})


def adjacent_bookmark(marks, position, direction):
    """Wrap around at either end so a single bookmark can also replay a play."""
    if not marks:
        return None
    if direction < 0:
        return marks[bisect_left(marks, position) - 1]
    return marks[bisect_right(marks, position) % len(marks)]


class ReviewTimeline(QSlider):
    pointer_activity = pyqtSignal()
    bookmark_selected = pyqtSignal(int)

    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setAccessibleName("Playback position")
        self.setMouseTracking(True)
        self.setRange(0, 0)
        self.setMinimumHeight(26)
        self.marks = ()
        self.loop_start = self.loop_end = None
        self.loop_enabled = False

    def _span(self):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderHandle, self
        )
        return handle.width() // 2, max(1, self.width() - handle.width()), option.upsideDown

    def _x(self, value):
        left, span, reverse = self._span()
        return left + QStyle.sliderPositionFromValue(0, self.maximum(), value, span, reverse)

    def _time_at(self, x):
        left, span, reverse = self._span()
        return QStyle.sliderValueFromPosition(0, self.maximum(), x - left, span, reverse)

    def _hit(self, x, y):
        # The playhead is often directly under a mark. Keep the track draggable.
        if y > self.height() // 2 - 5:
            return None
        value = self._time_at(x)
        index = bisect_left(self.marks, value)
        nearest = min(self.marks[max(0, index - 1):index + 1],
                      key=lambda ms: abs(ms - value), default=None)
        if nearest is not None and abs(self._x(nearest) - x) <= 4:
            return nearest
        return None

    def mousePressEvent(self, event):
        self.pointer_activity.emit()
        if event.button() != Qt.MouseButton.LeftButton or not self.maximum():
            return super().mousePressEvent(event)
        x = round(event.position().x())
        mark = self._hit(x, event.position().y())
        if mark is not None:
            self.bookmark_selected.emit(mark)
        else:
            self.setSliderDown(True)
            self.setSliderPosition(self._time_at(x))
        event.accept()

    def mouseMoveEvent(self, event):
        self.pointer_activity.emit()
        if not self.maximum():
            return
        x = round(event.position().x())
        value = self._time_at(x)
        if self.isSliderDown():
            self.setSliderPosition(value)
        else:
            mark = self._hit(x, event.position().y())
            if mark is not None:
                QToolTip.showText(event.globalPosition().toPoint(),
                                  f"Bookmark  {format_ms(mark, precise=True)}", self)
                return
        QToolTip.showText(event.globalPosition().toPoint(), format_ms(value, precise=True), self)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self.setSliderPosition(self._time_at(round(event.position().x())))
            self.setSliderDown(False)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.maximum():
            return
        painter = QPainter(self)
        mid = self.height() // 2
        if self.loop_start is not None:
            color = QColor("#49e6bb" if self.loop_enabled else "#92a2b6")
            start = self._x(self.loop_start)
            painter.fillRect(start - 1, mid + 5, 3, 7, color)
            if self.loop_end is not None:
                end = self._x(self.loop_end)
                painter.fillRect(end - 1, mid + 5, 3, 7, color)
                painter.fillRect(min(start, end), mid + 9, abs(end - start), 2, color)
        if self.marks:
            left, span, reverse = self._span()
            for mark in self.marks:
                x = left + QStyle.sliderPositionFromValue(0, self.maximum(), mark, span, reverse)
                painter.fillRect(x - 1, mid - 12, 3, 7, QColor("#ffc15a"))
