#!/bin/sh
# Installs wgame for the current user: the game into ~/.local/share/wgame
# and a launcher with its icon on the desktop. Run it from the unpacked
# package; run a newer package's copy to update. --uninstall removes both.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
dest=$data/wgame
desktop=$(xdg-user-dir DESKTOP 2>/dev/null || true)
desktop=${desktop:-$HOME/Desktop}

# v0.1.1 put a menu entry and themed icons here instead.
remove_menu_entry() {
    rm -f "$data/applications/wgame.desktop" \
        "$data/icons/hicolor/scalable/apps/wgame.svg" \
        "$data/icons/hicolor/256x256/apps/wgame.png"
}

case ${1:-} in
    --uninstall)
        rm -rf "$dest"
        rm -f "$desktop/wgame.desktop"
        remove_menu_entry
        echo "wgame removed"
        exit 0
        ;;
    "") ;;
    *)
        echo "usage: $0 [--uninstall]" >&2
        exit 2
        ;;
esac

for f in wgame wgame-pi wgame.svg wgame.png assets; do
    if [ ! -e "$here/$f" ]; then
        echo "$here/$f is missing: run this from the unpacked wgame package" >&2
        exit 1
    fi
done

# Running the installed copy again must not delete itself.
if [ "$here" != "$dest" ]; then
    rm -rf "$dest"
    mkdir -p "$dest"
    cp -R "$here"/. "$dest"/
fi

remove_menu_entry
mkdir -p "$desktop"
cat > "$desktop/wgame.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=wgame
GenericName=WW2 wargame
Comment=Normandy 1944: command British or German tanks
Exec="$dest/wgame-pi"
Icon=$dest/wgame.png
Terminal=false
EOF
# Some desktops only launch an executable .desktop file.
chmod +x "$desktop/wgame.desktop"
echo "wgame installed in $dest, with a launcher on the desktop"
