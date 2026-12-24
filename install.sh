#!/bin/sh
set -eu
cd "$(dirname "$0")"
tray=false
case "${1-}" in
  "") ;;
  --tray) tray=true ;;
  *) echo "Usage: $0 [--tray]" >&2; exit 2 ;;
esac
if $tray && ! /usr/bin/python3 -c "import PyQt6.QtWidgets, PyQt6.QtDBus"; then
  echo "The tray icon needs PyQt6 for /usr/bin/python3. See README.md." >&2
  exit 1
fi
data="$HOME/.local/share/razer-barracuda-x"
bin="$HOME/.local/bin"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
install -d "$data/barracuda" "$bin" "$units"
install -m 644 barracuda/*.py "$data/barracuda/"
install -m 644 packaging/razer-barracuda-x.service "$units/"
cat > "$bin/barracudactl" <<'LAUNCHER'
#!/bin/sh
cd "$HOME/.local/share/razer-barracuda-x" || exit 1
exec /usr/bin/python3 -m barracuda "$@"
LAUNCHER
chmod 755 "$bin/barracudactl"
systemctl --user daemon-reload
systemctl --user enable --now razer-barracuda-x.service
systemctl --user restart razer-barracuda-x.service

if $tray; then
  autostart="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
  applications="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
  install -d "$autostart" "$applications"
  cat > "$applications/razer-barracuda-x-tray.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Razer Barracuda X Battery
Comment=Show the headset battery in the system tray
Exec="$bin/barracudactl" tray
Icon=audio-headset
Categories=Utility;
DESKTOP
  cp "$applications/razer-barracuda-x-tray.desktop" "$autostart/"
  echo "The tray icon starts at login. To start it now, open Razer Barracuda X Battery from the applications menu."
fi
