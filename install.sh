#!/bin/sh
# Installs `ebk` in ~/.local/bin and starts the background watcher (systemd user service).
set -e
HERE=$(dirname "$(readlink -f "$0")")
mkdir -p ~/.local/bin ~/.config/systemd/user
ln -sf "$HERE/ebk" ~/.local/bin/ebk
ln -sf "$HERE/systemd/ebiblio-kobo.service" ~/.config/systemd/user/ebiblio-kobo.service
systemctl --user daemon-reload
systemctl --user enable --now ebiblio-kobo.service
echo "Installed. Logs: journalctl --user -u ebiblio-kobo -f"
