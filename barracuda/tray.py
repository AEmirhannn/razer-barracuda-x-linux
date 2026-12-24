"""Optional system tray icon. Requires PyQt6."""
import fcntl
import signal
import sys

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtDBus import QDBusConnection
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

NAME = "Razer Barracuda X (2022)"
REFRESH = 5
TRAY_WAIT = 30

GREEN = "#4ade80"
AMBER = "#fbbf24"
RED = "#f87171"
BLUE = "#38bdf8"
GREY = "#94a3b8"
EMPTY = "#1e293b"


def colour(battery):
    if battery is None:
        return GREY
    if battery["charging"]:
        return BLUE
    if battery["percent"] <= 20:
        return RED
    return AMBER if battery["percent"] <= 40 else GREEN


def draw(battery, size):
    """Draw headphones whose ear cups fill up with the battery level."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 64, size / 64)
    tint = QColor(colour(battery))
    outline = QPen(tint, 5)

    band = QPainterPath(QPointF(11, 32))
    band.cubicTo(QPointF(11, -3), QPointF(53, -3), QPointF(53, 32))
    painter.setPen(outline)
    painter.drawPath(band)

    level = battery["percent"] / 100 if battery else 0
    for left in (3.5, 40.5):
        cup = QRectF(left, 28.5, 20, 32)
        shape = QPainterPath()
        shape.addRoundedRect(cup, 7, 7)
        painter.fillPath(shape, QColor(EMPTY))
        painter.save()
        painter.setClipPath(shape)
        # Measure the level inside the outline, but fill beneath it to avoid seams.
        top = cup.bottom() - 2.5 - (cup.height() - 5) * level if level < 1 else cup.top()
        painter.fillRect(QRectF(cup.left(), top, cup.width(), cup.bottom() - top), tint)
        painter.restore()
        painter.setPen(outline)
        painter.drawPath(shape)

    if battery and battery["charging"]:
        bolt = QPolygonF(
            QPointF(x, y)
            for x, y in ((36, 16), (21, 40), (31, 40), (27, 59), (44, 33), (34, 33))
        )
        painter.setPen(QPen(QColor(EMPTY), 4, join=Qt.PenJoinStyle.RoundJoin))
        painter.drawPolygon(bolt)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("white"))
        painter.drawPolygon(bolt)
    painter.end()
    return pixmap


def icon(battery):
    result = QIcon()
    for size in (16, 22, 24, 32, 48, 64):
        result.addPixmap(draw(battery, size))
    return result


def details(battery, age):
    """Describe a reading. An age of None means that the service is not updating it."""
    if battery is None:
        status = "Battery service not running" if age is None else "No signal"
        lines = ["Battery: Unavailable", f"Status: {status}"]
    else:
        status = {True: "Charging", False: "On battery", None: "Cable status unknown"}
        source = "Estimated from voltage" if battery["estimated"] else "Reported by headset"
        lines = [
            f"Battery: {battery['percent']}%",
            f"Status: {status[battery['charging']]}",
            f"Reading: {source}",
        ]
    if age is not None:
        lines.append(f"Updated: {int(age)} s ago")
    return lines


class Tray:
    def __init__(self, read_status):
        self.read_status = read_status
        self.shown = object()  # Differs from any reading, so the first one is drawn.
        self.menu = QMenu()
        self.menu.addAction(NAME).setEnabled(False)
        self.lines = [self.menu.addAction("") for _ in range(4)]
        for action in self.lines:
            action.setEnabled(False)
        self.menu.addSeparator()
        self.menu.addAction("Quit").triggered.connect(QApplication.quit)
        self.menu.aboutToShow.connect(self.refresh)

        self.item = QSystemTrayIcon()
        self.item.setContextMenu(self.menu)
        self.refresh()
        self.timer = QTimer()
        self.timer.timeout.connect(self.refresh)
        self.timer.start(REFRESH * 1000)
        self.item.show()

    def refresh(self):
        battery, age = self.read_status()
        lines = details(battery, age)
        for index, action in enumerate(self.lines):
            action.setVisible(index < len(lines))
            action.setText(lines[index] if index < len(lines) else "")
        self.item.setToolTip("\n".join([NAME, *lines[:2]]))
        if battery != self.shown:
            self.item.setIcon(icon(battery))
            self.shown = battery


def tray_host_ready():
    bus = QDBusConnection.sessionBus().interface()
    return bus is not None and bus.isServiceRegistered("org.kde.StatusNotifierWatcher").value()


def run(read_status, lock_path):
    lock = open(lock_path, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("The tray icon is already running.", file=sys.stderr)
        return 0

    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = QApplication(["razer-barracuda-x-tray"])
    app.setApplicationDisplayName("Razer Barracuda X")
    app.setQuitOnLastWindowClosed(False)

    # At login this can start before the panel. Qt picks its tray backend once,
    # on first use, so give the panel time to appear before creating the icon.
    icons = []
    waiting = QTimer()
    attempts = iter(range(TRAY_WAIT))

    def start():
        if tray_host_ready() or next(attempts, None) is None:
            waiting.stop()
            icons.append(Tray(read_status))

    waiting.timeout.connect(start)
    waiting.start(1000)
    start()
    return app.exec()
