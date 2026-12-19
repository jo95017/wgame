#!/bin/sh
# Installs wgame for the current user: the game into ~/.local/share/wgame,
# a menu entry under Games, and its icon. Run it from the unpacked package;
# run a newer package's copy to update. --uninstall removes all three.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
dest=$data/wgame
apps=$data/applications
icons=$data/icons/hicolor

refresh() {
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$apps" || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -t "$icons" || true
    fi
}

case ${1:-} in
    --uninstall)
        rm -rf "$dest"
        rm -f "$apps/wgame.desktop" "$icons/scalable/apps/wgame.svg" \
            "$icons/256x256/apps/wgame.png"
        refresh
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

mkdir -p "$apps" "$icons/scalable/apps" "$icons/256x256/apps"
cp "$here/wgame.svg" "$icons/scalable/apps/wgame.svg"
cp "$here/wgame.png" "$icons/256x256/apps/wgame.png"
cat > "$apps/wgame.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=wgame
GenericName=WW2 wargame
Comment=Normandy 1944: command British or German tanks
Exec="$dest/wgame-pi"
Icon=wgame
Terminal=false
Categories=Game;StrategyGame;
EOF
refresh
echo "wgame installed in $dest; find it in the menu under Games"
