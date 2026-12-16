#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Adds Dupleecat Find to the user's application menu (only writes under ~/.local).
# To remove:  ./install-desktop.sh --uninstall
set -e
here="$(cd "$(dirname "$0")" && pwd)"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
apps="$data/applications"
icons="$data/icons/hicolor"

refresh() {
    command -v update-desktop-database >/dev/null && update-desktop-database -q "$apps" || true
    command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t -f "$icons" 2>/dev/null || true
    command -v kbuildsycoca6 >/dev/null && kbuildsycoca6 >/dev/null 2>&1 || true
}

if [ "$1" = "--uninstall" ]; then
    rm -f "$apps/dupleecat-find.desktop" "$icons/scalable/apps/dupleecat-find.svg"
    for s in 16 24 32 48 64 128 256; do rm -f "$icons/${s}x${s}/apps/dupleecat-find.png"; done
    refresh
    echo "Removed."
    exit 0
fi

install -Dm644 "$here/icons/dupleecat-find.svg" "$icons/scalable/apps/dupleecat-find.svg"
for s in 16 24 32 48 64 128 256; do
    install -Dm644 "$here/icons/dupleecat-find-$s.png" "$icons/${s}x${s}/apps/dupleecat-find.png"
done
mkdir -p "$apps"
# dupleecat-find.desktop is shared with the RPM package (Exec=dupleecat-find-gui); here
# the Exec line is redirected to the project launcher. \ | & are escaped for sed.
exec_path=$(printf '%s' "$here/dupleecat-find-gui" | sed 's/[\\|&]/\\&/g')
sed "s|^Exec=.*|Exec=\"$exec_path\"|" "$here/dupleecat-find.desktop" > "$apps/dupleecat-find.desktop"
refresh
echo "Installed: $apps/dupleecat-find.desktop"
