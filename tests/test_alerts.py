import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from barracuda import __main__ as cli
from barracuda import alerts


def reading(percent, charging=False):
    return dict(percent=percent, charging=charging, estimated=False)


class LowBatteryAlertTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.delivered = True
        self.alert = alerts.LowBatteryAlert(self.notify)

    def notify(self, percent, critical):
        self.sent.append((percent, critical))
        return self.delivered

    def feed(self, *readings):
        for battery in readings:
            self.alert.update(battery)

    def test_warns_once_at_each_level(self):
        self.feed(*(reading(p) for p in (22, 21, 20, 19, 11, 10, 9, 1)))
        self.assertEqual(self.sent, [(20, False), (10, True)])

    def test_first_reading_below_both_levels_sends_only_the_critical_one(self):
        self.feed(reading(8), reading(8))
        self.assertEqual(self.sent, [(8, True)])

    def test_silent_while_charging(self):
        self.feed(reading(15, True), reading(5, True))
        self.assertEqual(self.sent, [])

    def test_unknown_cable_status_still_warns(self):
        self.feed(reading(15, None))
        self.assertEqual(self.sent, [(15, False)])

    def test_charging_rearms(self):
        self.feed(reading(15), reading(16, True), reading(17))
        self.assertEqual(self.sent, [(15, False), (17, False)])

    def test_charged_while_switched_off_rearms(self):
        self.feed(reading(9), None, reading(90), reading(20), reading(10))
        self.assertEqual(self.sent, [(9, True), (20, False), (10, True)])

    def test_jitter_and_lost_signal_do_not_repeat(self):
        self.feed(reading(20), reading(22), reading(20), None, reading(19))
        self.feed(reading(10), reading(12), reading(10))
        self.assertEqual(self.sent, [(20, False), (10, True)])

    def test_undelivered_notification_is_retried(self):
        self.delivered = False
        self.feed(reading(18))
        self.delivered = True
        self.feed(reading(18), reading(18))
        self.assertEqual(self.sent, [(18, False), (18, False)])


class SendNotificationTest(unittest.TestCase):
    def test_urgency(self):
        for critical, urgency in ((False, "normal"), (True, "critical")):
            with mock.patch.object(alerts.subprocess, "run") as run:
                self.assertTrue(alerts.send_notification(12, critical))
            self.assertIn(f"--urgency={urgency}", run.call_args.args[0])

    def test_failures_are_reported_not_raised(self):
        for error in (
            FileNotFoundError("notify-send"),
            subprocess.CalledProcessError(1, "notify-send"),
            subprocess.TimeoutExpired("notify-send", 10),
        ):
            with (
                mock.patch.object(alerts.subprocess, "run", side_effect=error),
                mock.patch.object(alerts.sys, "stderr"),
            ):
                self.assertFalse(alerts.send_notification(12, False))


class ServeTest(unittest.TestCase):
    def test_service_publishes_reading_and_warns(self):
        class Stop(Exception):
            pass

        with (
            tempfile.TemporaryDirectory() as directory,
            mock.patch.object(cli, "read_battery", return_value=reading(12)),
            mock.patch.object(cli.time, "sleep", side_effect=Stop),
            mock.patch.object(alerts.subprocess, "run") as run,
        ):
            path = Path(directory) / "run" / "battery.json"
            with self.assertRaises(Stop):
                cli.serve(path)
            self.assertIn('"percent": 12', path.read_text())
        run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
