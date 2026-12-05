#!/usr/bin/env bash
#
# install.sh — sets up sway (NVIDIA + Ryzen) + waybar + dunst + all configs
# from the sway-ryzen branch of this dotfiles repo.
#
# Tailored for an NVIDIA proprietary-driver system where sway must launch
# with --unsupported-gpu (avoids the GDM "unsupported GPU" session refusal).
# The session desktop entry below carries that flag at user level, so it
# survives sway package updates (which revert the system copy).
#
# Usage:
#   ./install.sh              # full install (deps, configs, scripts, wallpaper, session)
#   ./install.sh --gtk        # also install the GTK settings (Espectro/Pop theme refs)
#   ./install.sh --no-deps    # skip system package install (you handle deps)
#   ./install.sh --home DIR   # install into DIR instead of $HOME (testing)
#
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_HOME="${HOME}"
INSTALL_GTK=0
INSTALL_DEPS=1

while [ $# -gt 0 ]; do
  case "$1" in
    --gtk)      INSTALL_GTK=1 ;;
    --no-deps)  INSTALL_DEPS=0 ;;
    --home)     shift; TARGET_HOME="${1:---home needs a path}" ;;
    --help|-h)  grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1 (see --help)" >&2; exit 1 ;;
  esac
  shift
done

log()  { printf '\n\033[1;36m== %s ==\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[warn]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[error]\033[0m %s\n' "$*" >&2; exit 1; }

command -v git >/dev/null || die "git is required"

# ---------------------------------------------------------------- package mgr
detect_pkg() {
  if   command -v pacman; then PKG=pacman
  elif command -v dnf;    then PKG=dnf
  elif command -v yum;    then PKG=yum
  elif command -v apt-get; then PKG=apt
  elif command -v zypper; then PKG=zypper
  elif command -v brew;   then PKG=brew
  else PKG=""
  fi
}

pkg_install() {
  local pkgs=("$@")
  [ "${#pkgs[@]}" -eq 0 ] && return 0
  case "$PKG" in
    pacman)  pacman --noconfirm -S --needed "${pkgs[@]}" ;;
    dnf|yum) sudo dnf install -y "${pkgs[@]}" ;;
    apt)     sudo apt-get update -qq && sudo apt-get install -y "${pkgs[@]}" ;;
    zypper)  sudo zypper --non-interactive install "${pkgs[@]}" ;;
    brew)    brew install "${pkgs[@]}" ;;
    *) warn "no package manager found; install manually: ${pkgs[*]}"; return 1 ;;
  esac
}

aur_install() {
  local helper=""
  command -v yay  && helper=yay
  command -v paru && helper=paru
  if [ -z "$helper" ]; then
    warn "yay/paru not found; skipping AUR extras: $*"
    return 0
  fi
  $helper --noconfirm -S --needed "$@"
}

# --------------------------------------------------------- 1. system deps
if [ "$INSTALL_DEPS" -eq 1 ]; then
  log "1/7 Detecting distro and installing system dependencies"
  detect_pkg
  [ -n "$PKG" ] || warn "no known package manager detected — continuing with configs only"

  case "$PKG" in
    pacman)
      # Core: sway + bar + notifications + terminal + launcher + screenshot +
      # audio + backlight + wallpaper + keyring + tiling helper.
      # NVIDIA proprietary drivers are expected already installed on the
      # target box; this list does NOT touch the driver stack.
      pkg_install sway foot wofi dunst grim slurp wl-clipboard swaylock \
        imagemagick brightnessctl jq swaybg gnome-keyring keyd \
        autotiling playerctl bluez bluez-utils networkmanager \
        ttf-cascadia-mono-nerd pavucontrol btop \
        python-gobject gtk3 gtk-layer-shell cava
      # GPU module (scripts/gpu.sh) needs nvidia-smi from nvidia-utils.
      pkg_install nvidia-utils 2>/dev/null || \
        warn "nvidia-utils not in repos — install it with your NVIDIA driver (GPU module needs nvidia-smi)"
      # AUR-only: TUIs the bar/handlers launch, plus a light polkit agent.
      aur_install bluetui impala lxpolkit
      ;;
    dnf|yum)
      pkg_install sway foot wofi dunst grim slurp wl-clipboard swaylock \
        ImageMagick brightnessctl jq swaybg gnome-keyring keyd \
        autotiling playerctl bluez bluez-tools NetworkManager \
        ttf-cascadia pavucontrol btop python3-gobject gtk3 gtk-layer-shell
      warn "AUR-only extras (bluetui, impala, lxpolkit) have no dnf build — see README"
      ;;
    apt)
      pkg_install sway foot wofi dunst grim slurp wl-clipboard swaylock \
        imagemagick brightnessctl jq swaybg gnome-keyring \
        playerctl bluez network-manager pavucontrol btop \
        python3-gi gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1
      warn "autotiling, keyd and lxpolkit may not be packaged on your release — see README"
      ;;
    *)
      warn "package map not implemented for '$PKG' — see README for the dependency list"
      ;;
  esac

  # sunsetr (blue-light filter, waybar bluelight module): not in official
  # repos, build from crates.io on every distro.
  if ! command -v sunsetr >/dev/null; then
    if command -v cargo >/dev/null; then
      log "sunsetr not found — building from crates.io via cargo"
      cargo install --locked sunsetr
    else
      warn "sunsetr not found and no rust toolchain — the waybar bluelight module will be inert."
    fi
  fi
else
  log "1/7 Dependencies (skipped via --no-deps)"
fi

# ------------------------------------------------------------- 2. waybar
# Built locally from a pinned upstream tag plus the workspace-strip patch
# (adds the niri/workspace-strip module; the shared bar uses niri/workspaces,
# not the strip, but the patch is kept for the local build). Installed to
# ~/.local/bin/waybar so launch.sh starts exactly this binary instead of the
# distro package. config.sway (the shared sway+niri bar) only needs the stock
# sway/workspaces + niri/workspaces modules, so the bar still works under
# both sessions even if this build is skipped.
log "2/7 Building waybar (upstream 0.16.0 + workspace-strip patch)"

build_waybar_deps() {
  case "$PKG" in
    pacman)
      pkg_install base-devel meson ninja glib2 gtkmm3 gtk-layer-shell \
        libpipewire playerctl libmpdclient libnl jsoncpp libevdev \
        libinput libjack wireplumber upower fmt spdlog libsystemd \
        dbusmenu-gtk libpulse libmm-glib git
      ;;
    dnf|yum)
      sudo dnf install -y git meson ninja-build gtkmm3-devel gtk-layer-shell-devel \
        libpipewire-devel jsoncpp-devel libnl3-devel libevdev-devel libinput-devel \
        jack2-devel wireplumber-devel upower-devel fmt-devel spdlog-devel \
        systemd-devel libmpdclient-devel dbusmenu-gtk3-devel
      ;;
    apt)
      sudo apt-get install -y git meson ninja-build g++ libglib2.0-dev \
        libgtkmm-3.0-dev libgtk-layer-shell-dev libpipewire-0.3-dev \
        libjsoncpp-dev libnl-3-dev libnl-genl-3-dev libevdev-dev libinput-dev \
        libjack-jackd2-dev libwireplumber-0.5-dev libupower-glib-dev \
        libfmt-dev libspdlog-dev libsystemd-dev libmpdclient-dev libdbusmenu-gtk3-dev
      ;;
    *) warn "install waybar build deps manually: meson ninja gtkmm3 gtk-layer-shell glib2 libpipewire jsoncpp libnl libevdev libinput libjack wireplumber upower fmt spdlog libsystemd libmpdclient dbusmenu-gtk3" ;;
  esac
}
if [ "$INSTALL_DEPS" -eq 1 ]; then build_waybar_deps || true; fi

WAYBAR_TAG="0.16.0"
WAYBAR_PATCH="$REPO_DIR/patches/waybar-workspace-strip.patch"
if [ -f "$WAYBAR_PATCH" ]; then
  BUILD_ROOT="$(mktemp -d)"
  trap 'rm -rf "$BUILD_ROOT"' EXIT
  if git clone --quiet --depth 1 --branch "$WAYBAR_TAG" \
       https://github.com/Alexays/Waybar "$BUILD_ROOT/src" 2>/dev/null; then
    git -C "$BUILD_ROOT/src" apply "$WAYBAR_PATCH" || die "workspace-strip patch failed to apply"
    meson setup "$BUILD_ROOT/build" "$BUILD_ROOT/src" \
      -Dtests=disabled -Dman-pages=disabled -Dcava=disabled -Dgps=disabled \
      -Dwwan=disabled -Dlogin-proxy=false -Dsndio=disabled -Drfkill=disabled \
      >/dev/null || die "waybar meson setup failed (missing build deps?)"
    meson compile -C "$BUILD_ROOT/build" >/dev/null || die "waybar build failed"
    install -Dm755 "$BUILD_ROOT/build/waybar" "$TARGET_HOME/.local/bin/waybar"
    echo "waybar: built $WAYBAR_TAG + workspace-strip patch -> ~/.local/bin/waybar"
  else
    warn "could not clone waybar $WAYBAR_TAG — falling back to distro waybar"
    warn "(config.sway works with stock waybar; the workspace-strip module needs the patch)"
  fi
else
  warn "patches/waybar-workspace-strip.patch missing — falling back to distro waybar"
fi

# ------------------------------------------------------- 3. config dirs
install_config_dir() {
  local src="$1" dst="$2"
  mkdir -p "$dst"
  if [ -d "$dst" ] && [ -n "$(ls -A "$dst" 2>/dev/null)" ]; then
    local stamp; stamp="$(date +%Y%m%d)"
    for f in "$dst"/*; do
      [ -f "$f" ] && cp -a "$f" "$f.pre-install.$stamp"
    done
    warn "backed up existing $dst files to *.pre-install.$stamp"
  fi
  # Copy only real files, never caches or editor leftovers. rsync is avoided
  # so the script has no extra runtime dependency. The tests/ tree (fixtures +
  # unit tests for workspace_overview.py) is developer-only, so it is skipped.
  ( cd "$src" && find . -type f \
      ! -path '*/__pycache__/*' ! -name '*.pyc' \
      ! -path './tests/*' \
      ! -name '*.bak' ! -name '*.bak.*' ! -name '*.orig' \
      ! -name '*.pre-install.*' ! -name '*~' \
      -exec install -Dm644 {} "$dst"/{} \; )
}

log "3/7 Installing configs"
install_config_dir "$REPO_DIR/config/sway"    "$TARGET_HOME/.config/sway"
install_config_dir "$REPO_DIR/config/waybar"  "$TARGET_HOME/.config/waybar"
install_config_dir "$REPO_DIR/config/dunst"   "$TARGET_HOME/.config/dunst"
install_config_dir "$REPO_DIR/config/mako"   "$TARGET_HOME/.config/mako"
install_config_dir "$REPO_DIR/config/foot"    "$TARGET_HOME/.config/foot"
install_config_dir "$REPO_DIR/config/ghostty" "$TARGET_HOME/.config/ghostty"
install_config_dir "$REPO_DIR/config/sunsetr" "$TARGET_HOME/.config/sunsetr"
install_config_dir "$REPO_DIR/config/niri"    "$TARGET_HOME/.config/niri"

# Rewrite the absolute /home/kk paths baked into the configs to this user's
# $HOME (sway/config, waybar/config.sway, waybar/launch.sh, niri/config.kdl).
for d in "$TARGET_HOME/.config/sway" "$TARGET_HOME/.config/waybar" "$TARGET_HOME/.config/niri"; do
  [ -d "$d" ] || continue
  grep -rlI '/home/kk' "$d" 2>/dev/null | while read -r f; do
    sed -i "s|/home/kk|$TARGET_HOME|g" "$f"
  done
done

chmod +x "$TARGET_HOME/.config/sway/"*.sh \
         "$TARGET_HOME/.config/sway/"*.py \
         "$TARGET_HOME/.config/waybar/launch.sh" \
         "$TARGET_HOME/.config/waybar/power-menu.sh" \
         "$TARGET_HOME/.config/waybar/scripts/"*.sh \
         "$TARGET_HOME/.config/waybar/scripts/"*.py 2>/dev/null || true

# keyd: tapping Super alone synthesizes Mod+Grave (sway binds that to wofi's
# window list). Optional — without it, Mod+Grave still works and Super stays
# a plain modifier.
if command -v keyd >/dev/null; then
  if sudo mkdir -p /etc/keyd && \
     sudo cp -a "$REPO_DIR/config/keyd/default.conf" /etc/keyd/default.conf && \
     sudo systemctl enable --now keyd.service; then
    echo "keyd: installed + enabled (tap Super = window list)"
  else
    warn "keyd config/enable failed — Super tap stays a plain modifier"
  fi
else
  warn "keyd not installed — Super tap won't open the window list (Mod+Grave still works)"
fi

# ----------------------------------------------------------- 4. tools
log "4/7 Installing helper tools"
mkdir -p "$TARGET_HOME/.local/bin"
for t in "$REPO_DIR"/tools/*; do
  [ -f "$t" ] && install -m755 "$t" "$TARGET_HOME/.local/bin/$(basename "$t")"
done

# ----------------------------------------------------------- 5. wallpaper
log "5/7 Installing wallpaper"
mkdir -p "$TARGET_HOME/Pictures"
cp -a "$REPO_DIR"/wallpaper/* "$TARGET_HOME/Pictures/" 2>/dev/null || \
  warn "no wallpaper files found in repo"

# ---------------------------------------------- 6. sway session entry (NVIDIA)
# On NVIDIA proprietary drivers sway must launch with --unsupported-gpu or it
# refuses to start ("Proprietary Nvidia drivers are in use"). The user-level
# entry is preferred over editing /usr/share/wayland-sessions/sway.desktop,
# which gets reverted on every sway package update.
log "6/7 Installing sway session entry (--unsupported-gpu for NVIDIA)"
SESSION_DIR="$TARGET_HOME/.local/share/wayland-sessions"
install -Dm644 "$REPO_DIR/files/wayland-sessions/sway.desktop" "$SESSION_DIR/sway.desktop"
echo "session: $SESSION_DIR/sway.desktop (Exec=sway --unsupported-gpu)"

# --------------------------------------------------------- 7. verify
log "7/7 Verifying"
if [ "$INSTALL_GTK" -eq 1 ]; then
  log "Also installing GTK settings (--gtk)"
  install_config_dir "$REPO_DIR/config/gtk-3.0" "$TARGET_HOME/.config/gtk-3.0"
  install_config_dir "$REPO_DIR/config/gtk-4.0" "$TARGET_HOME/.config/gtk-4.0"
  warn "settings.ini references the 'Espectro' GTK3 theme and 'Pop' icon theme, which are"
  warn "not vendored here (theme trees are large / distro-specific). Install them separately,"
  warn "or GTK falls back to defaults."
fi

command -v sway && sway --version 2>/dev/null | head -1 || warn "sway not on PATH"
if [ -x "$TARGET_HOME/.local/bin/waybar" ]; then
  "$TARGET_HOME/.local/bin/waybar" --version 2>/dev/null | tail -1 || true
else
  command -v waybar >/dev/null && waybar --version 2>/dev/null | tail -1 || warn "waybar not found"
fi
echo
echo "Installed configs:"
find "$TARGET_HOME/.config/sway" "$TARGET_HOME/.config/waybar" \
     "$TARGET_HOME/.config/dunst" "$TARGET_HOME/.config/foot" \
  -type f ! -name '*.pre-install.*' ! -name '*.bak*' 2>/dev/null \
  | sed "s|$TARGET_HOME|~|" | sort

echo
log "Done"
cat <<EOF

Next steps:
  1. Log out and pick "Sway" at your login manager (GDM/SDDM).
     The entry passes --unsupported-gpu for NVIDIA.
  2. waybar starts automatically via sway's exec_always in the config.
  3. nvidia-smi must work for the GPU module -- verify: nvidia-smi -L

NVIDIA notes:
  - Ensure nvidia-drm modeset=1 (kernel param nvidia-drm.modeset=1, or
    /etc/modprobe.d/nvidia-drm.conf containing:
      options nvidia-drm modeset=1)
  - This config deliberately has NO swayidle DPMS timer: unattended GPU
    power-off can leave the display black on nvidia-drm wake. Lock with
    Mod+L; switch the monitor off manually with Mod+Shift+O.

Branch layout: sway-ryzen is a self-contained sway port (sway + bar + dunst
+ foot + keyd). The main branch holds the niri setup. They share
waybar/dunst/foot, so both sessions can coexist on one machine.
EOF
