#!/bin/sh
# keybinds-help.sh — sway port of niri's Mod+/ cheat sheet.
# Parses the live sway config and lists bindsym lines in a floating foot
# window. The stty wait mirrors niri's helper: foot applies -W after the
# shell starts, and a less that sees the default 24-row size paints a half
# page with no later SIGWINCH to fix it.
exec foot -a sway-keybinds -W 96x40 -f 'CaskaydiaMono Nerd Font:size=12' -e sh -c '
    i=0
    while [ "$(stty size 2>/dev/null | cut -d" " -f1)" != "40" ] && [ $i -lt 100 ]; do
        sleep 0.05
        i=$((i+1))
    done
    grep -E "^[[:space:]]*bindsym" "$HOME/.config/sway/config" |
        sed -E "s/^[[:space:]]*bindsym[[:space:]]+//;
                s/exec --no-startup-id /exec /;
                s/exec /  ->  /" |
        grep -v "^mode" |
        less -R -X'
