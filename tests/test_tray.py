import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from barracuda import __main__ as cli

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from barracuda import tray
except ImportError:
    tray = None


def reading(percent, charging=False, estimated=False):
    return dict(percent=percent, charging=charging, estimated=estimated)


class ReadStatusTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "battery.json"

    def write(self, age, battery):
        updated = time.monotonic() - age
        self.path.write_text(json.dumps(dict(updated_monotonic=updated, battery=battery)))

    def test_fresh_reading(self):
        self.write(20, reading(65))
        battery, age = cli.read_status(self.path)
        self.assertEqual(battery, reading(65))
        self.assertAlmostEqual(age, 20, delta=1)

    def test_fresh_without_signal(self):
        self.write(20, None)
        battery, age = cli.read_status(self.path)
        self.assertIsNone(battery)
        self.assertIsNotNone(age)

    def test_stale_missing_or_invalid(self):
        self.assertEqual(cli.read_status(self.path), (None, None))
        self.write(121, reading(65))
        self.assertEqual(cli.read_status(self.path), (None, None))
        self.write(-5, reading(65))
        self.assertEqual(cli.read_status(self.path), (None, None))
        for text in ("", "null", "{}", '{"updated_monotonic": "x"}'):
            self.path.write_text(text)
            self.assertEqual(cli.read_status(self.path), (None, None))


class CommandTest(unittest.TestCase):
    def test_missing_pyqt_is_explained(self):
        with (
            mock.patch.dict(os.environ, XDG_RUNTIME_DIR="/nonexistent"),
            mock.patch.dict("sys.modules", {"barracuda.tray": None}),
            mock.patch.object(cli.sys, "argv", ["barracudactl", "tray"]),
            mock.patch.object(cli.sys, "stderr") as stderr,
        ):
            self.assertEqual(cli.main(), 1)
        self.assertIn("PyQt6", str(stderr.write.call_args_list))


@unittest.skipIf(tray is None, "PyQt6 is not installed")
class DetailsTest(unittest.TestCase):
    def test_discharging(self):
        self.assertEqual(
            tray.details(reading(65), 20.4),
            [
                "Battery: 65%",
                "Status: On battery",
                "Reading: Reported by headset",
                "Updated: 20 s ago",
            ],
        )

    def test_charging_and_estimated(self):
        lines = tray.details(reading(60, True, True), 1)
        self.assertIn("Status: Charging", lines)
        self.assertIn("Reading: Estimated from voltage", lines)

    def test_unknown_cable(self):
        self.assertIn("Status: Cable status unknown", tray.details(reading(60, None), 1))

    def test_no_signal_and_stopped_service_differ(self):
        self.assertIn("Status: No signal", tray.details(None, 5))
        self.assertIn("Status: Battery service not running", tray.details(None, None))


@unittest.skipIf(tray is None, "PyQt6 is not installed")
class IconTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = tray.QApplication.instance() or tray.QApplication(["test"])

    def test_colour_levels(self):
        for percent, colour in (
            (100, tray.GREEN), (41, tray.GREEN), (40, tray.AMBER), (21, tray.AMBER),
            (20, tray.RED), (0, tray.RED),
        ):
            self.assertEqual(tray.colour(reading(percent)), colour, percent)
        self.assertEqual(tray.colour(reading(5, True)), tray.BLUE)
        self.assertEqual(tray.colour(reading(65, None)), tray.GREEN)
        self.assertEqual(tray.colour(None), tray.GREY)

    def filled(self, battery, size=64):
        image = tray.draw(battery, size).toImage()
        expected = tray.QColor(tray.colour(battery)).rgb()
        return sum(
            image.pixel(x, y) == expected for x in range(size) for y in range(size)
        )

    def test_ear_cups_fill_with_level(self):
        for levels in ((0, 5, 20), (41, 65, 95, 100)):
            amounts = [self.filled(reading(p)) for p in levels]
            self.assertEqual(amounts, sorted(set(amounts)))

    def test_all_tray_sizes_are_available(self):
        sizes = {size.width() for size in tray.icon(reading(65)).availableSizes()}
        self.assertLessEqual({16, 22, 24, 32, 48}, sizes)


if __name__ == "__main__":
    unittest.main()
