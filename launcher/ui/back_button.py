"""The round "back to the main screen" button that floats over apps.

TuxMath and TuxTyping take over the mouse while they run, so clicks
never reach any other window. The button therefore watches the mouse
position itself (XQueryPointer works regardless), and lifts and redraws
itself because those games also draw over everything.
"""
import ctypes
import time

from PyQt5.QtCore import QPointF, QRect, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QPainter, QPen, QPolygonF, QRegion
from PyQt5.QtWidgets import QApplication, QWidget

SIZE = 46
MARGIN = 2
POLL_MS = 30
LIFT_EVERY = 15  # polls
HOLD_SECONDS = 5
LEFT_BUTTON = 1 << 8  # X11 Button1Mask


class _Mouse:
    """Position and left-button state, from the X server."""

    def __init__(self):
        x11 = ctypes.CDLL("libX11.so.6")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        x11.XQueryPointer.argtypes = [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_void_p] * 7
        self._query = x11.XQueryPointer
        self._display = x11.XOpenDisplay(None)
        if not self._display:
            raise OSError("no X display")
        self._root = x11.XDefaultRootWindow(self._display)
        self._out = (
            [ctypes.c_ulong() for _ in range(2)]
            + [ctypes.c_int() for _ in range(4)]
            + [ctypes.c_uint()]
        )

    def read(self):
        self._query(self._display, self._root, *[ctypes.byref(v) for v in self._out])
        return self._out[2].value, self._out[3].value, bool(self._out[6].value & LEFT_BUTTON)


class BackButton(QWidget):
    pressed = pyqtSignal()
    held = pyqtSignal()  # still down after HOLD_SECONDS

    def __init__(self):
        # Bypassing the window manager: Openbox would maximize it.
        super().__init__(None, Qt.X11BypassWindowManagerHint | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(SIZE, SIZE)
        self.setMask(QRegion(QRect(0, 0, SIZE, SIZE), QRegion.Ellipse))
        try:
            self._mouse = _Mouse()
        except OSError:
            self._mouse = None  # mousePressEvent still works in most apps
        self._was_down = True
        self._down_since = None
        self._last_press = 0.0
        self._polls = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)

    def start(self) -> None:
        self._was_down = True  # ignore the click that opened the app
        self._down_since = None
        self._lift()
        self.show()
        self._timer.start(POLL_MS)

    def stop(self) -> None:
        self._timer.stop()
        self.hide()

    def _lift(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is not None:  # briefly None while a game changes the resolution
            area = screen.geometry()
            self.move(area.right() - SIZE - MARGIN + 1, area.bottom() - SIZE - MARGIN + 1)
        self.raise_()
        self.repaint()

    def _poll(self) -> None:
        self._polls += 1
        if self._polls % LIFT_EVERY == 0:
            self._lift()
        if self._mouse is None:
            return
        x, y, down = self._mouse.read()
        inside = self.geometry().contains(x, y)
        if down and not self._was_down and inside:
            self._down_since = time.monotonic()
            self._press()
        elif not down or not inside:
            self._down_since = None
        elif self._down_since and time.monotonic() - self._down_since > HOLD_SECONDS:
            self._down_since = None
            self.held.emit()
        self._was_down = down

    def _press(self) -> None:
        # The same click can arrive both ways: here and by _poll.
        if time.monotonic() - self._last_press > 0.5:
            self._last_press = time.monotonic()
            self.pressed.emit()

    def mousePressEvent(self, _event) -> None:
        self._press()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#2E7D32"))
        painter.setPen(QPen(QColor("white"), 3))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(3, 3, SIZE - 6, SIZE - 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor("white")))
        middle = SIZE / 2
        painter.drawPolygon(QPolygonF([
            QPointF(middle, 10), QPointF(middle + 13, 23), QPointF(middle - 13, 23),
        ]))
        painter.drawRect(int(middle) - 9, 23, 18, 11)
        painter.fillRect(int(middle) - 3, 27, 6, 7, QColor("#2E7D32"))
