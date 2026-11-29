#!/bin/sh
# Single Waybar entry point for ALL sessions (niri, Hyprland and sway).
#
# niri and sway share ONE customized bar (config.sway). That file lists
# both sway/* and niri/* modules; each compositor renders its own and
# silently ignores the other's. So detection still tells us *which*
# session is running, but both map to the same config file.
#
# Hyprland keeps its own config.hyprland.
#
# Detection order:
#   1. HYPRLAND_INSTANCE_SIGNATURE / WAYLAND_DISPLAY-backed hyprctl  -> hyprland
#   2. XDG_CURRENT_DESKTOP contains sway / niri                      -> sway (shared bar)
#   3. a live swaymsg socket (SWAYSOCK)                              -> sway
#   4. a live `niri msg` socket                                      -> sway (shared bar)
#   5. a live hyprctl                                                -> hyprland
#   6. default                                                       -> sway (shared bar)
#
# Override for testing: WAYBAR_SESSION=hyprland|sway

set -u

WAYBAR=/home/kk/.local/bin/waybar
[ -x "$WAYBAR" ] || WAYBAR=$(command -v waybar)

detect() {
    if [ -n "${WAYBAR_SESSION:-}" ]; then
        echo "$WAYBAR_SESSION"
        return
    fi
    if [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
        echo hyprland
        return
    fi
    case "${XDG_CURRENT_DESKTOP:-}" in
        *Hyprland*) echo hyprland; return ;;
        *sway*)     echo sway;     return ;;
        # niri shares config.sway with sway (both module sets live in it).
        *niri*)     echo sway;     return ;;
    esac
    # Socket probes: cheap, and correct even when the env is not exported.
    if command -v hyprctl >/dev/null 2>&1 && hyprctl -j monitors >/dev/null 2>&1; then
        echo hyprland
        return
    fi
    if command -v swaymsg >/dev/null 2>&1 && swaymsg -t get_version >/dev/null 2>&1; then
        echo sway
        return
    fi
    if command -v niri >/dev/null 2>&1 && niri msg version >/dev/null 2>&1; then
        echo sway
        return
    fi
    echo sway
}

SESSION=$(detect)
CONF="$HOME/.config/waybar/config.$SESSION"

if [ ! -f "$CONF" ]; then
    echo "waybar launch: no config for session '$SESSION' ($CONF)" >&2
    exit 1
fi

# One bar per session: clear any stale instance from a previous login.
# Wait for it to actually exit — pkill returns immediately, and starting a
# second bar before the old one drops its layer surface gives two bars
# fighting over the same output (seen as a blank/wrong-format bar).
pkill -x waybar 2>/dev/null || true
n=0
while pgrep -x waybar >/dev/null 2>&1 && [ "$n" -lt 50 ]; do
    sleep 0.1
    n=$((n + 1))
done

# exec so the bar inherits the compositor's environment (WAYLAND_DISPLAY,
# HYPRLAND_INSTANCE_SIGNATURE, ...) rather than a detached shell's.
exec "$WAYBAR" -c "$CONF"
