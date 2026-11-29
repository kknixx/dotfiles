#!/bin/sh
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
# Power menu: opens at the top-right of the output (below the waybar
# power icon). wofi --location top_right anchors there natively.

WIDTH=120     # menu width (px)
BAR_H=40      # waybar height (px) + a little breathing room

choice=$(wofi --show dmenu --title "Power" --width "$WIDTH" \
    --location top_right --yoffset "$BAR_H" <<EOF
Logout
Suspend
Reboot
Power Off
EOF
) || exit 0

case "$choice" in
  Logout)
    # Detect the running compositor so Logout works under both sway and niri.
    case "${XDG_CURRENT_DESKTOP:-}" in
      *niri*) niri msg action quit --skip-confirmation ;;
      *sway*) swaymsg exit ;;
      *)      # fallback: let the session manager handle it
              systemctl --user stop graphical-session.target 2>/dev/null \
                || loginctl terminate-session "$XDG_SESSION_ID" 2>/dev/null ;;
    esac
    ;;
  Suspend)
    systemctl suspend
    ;;
  Reboot)
    systemctl reboot
    ;;
  "Power Off")
    systemctl poweroff
    ;;
esac
