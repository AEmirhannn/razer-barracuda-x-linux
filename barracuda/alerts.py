import subprocess
import sys

LOW = 20
CRITICAL = 10
# The level must recover this far before warning again, so that a reading
# hovering around a threshold does not repeat the notification.
REARM_MARGIN = 5


def send_notification(percent, critical):
    """Show a desktop notification. Return whether it was delivered."""
    command = [
        "notify-send",
        "--app-name=Razer Barracuda X",
        f"--urgency={'critical' if critical else 'normal'}",
        f"--icon={'battery-caution' if critical else 'battery-low'}",
        f"Headset battery {'critically low' if critical else 'low'}",
        f"Razer Barracuda X: {percent}% left. Connect the USB cable to charge.",
    ]
    try:
        subprocess.run(command, check=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Low battery notification failed: {error}", file=sys.stderr)
        return False
    return True


class LowBatteryAlert:
    """Warn once at each threshold until the headset is charged."""

    def __init__(self, notify=send_notification):
        self.notify = notify
        self.warned = None  # Lowest threshold already announced.

    def update(self, battery):
        if battery is None:
            return
        if battery["charging"]:
            self.warned = None
            return

        percent = battery["percent"]
        if self.warned is not None and percent >= self.warned + REARM_MARGIN:
            self.warned = LOW if percent < LOW + REARM_MARGIN else None

        threshold = CRITICAL if percent <= CRITICAL else LOW if percent <= LOW else None
        if threshold is None or (self.warned is not None and self.warned <= threshold):
            return
        # An undelivered warning is retried on the next reading: the service can
        # start before the desktop's notification daemon.
        if self.notify(percent, threshold == CRITICAL):
            self.warned = threshold
