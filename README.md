# dotfiles — sway (NVIDIA + Ryzen) + waybar + dunst

Reproducible **sway** Wayland session with a customized waybar: live system
stats (CPU / MEM / CPU temp / GPU util / VRAM / GPU temp), network arrows,
Bluetooth device batteries, blue-light toggle, floating keybinding
cheat-sheet window, power menu, app switching, dynamic split tiling, and
notification handling via dunst.

This branch (`sway-ryzen`) is a self-contained sway port of the niri setup on
`main`. It is tailored for an **NVIDIA proprietary driver** box (the session
entry passes `--unsupported-gpu`) running a Ryzen CPU (`k10temp` drives the
bar's temperature module).

## Quick start

```sh
git clone -b sway-ryzen https://github.com/kknixx/dotfiles
cd dotfiles
./install.sh            # deps + waybar build + configs + tools + wallpaper + session entry
# ./install.sh --gtk    # also install GTK settings (Espectro/Pop theme refs)
```

Then choose the **Sway** session at your login manager.

### Options

| flag         | effect                                          |
|--------------|-------------------------------------------------|
| `--gtk`      | also copy `~/.config/gtk-3.0` / `gtk-4.0`       |
| `--no-deps`  | skip system package install (you handle deps)   |
| `--home DIR` | install into DIR instead of `$HOME` (testing)   |

## NVIDIA requirement (read this first)

sway refuses to start on the NVIDIA proprietary driver unless launched with
`--unsupported-gpu`. `install.sh` writes a **user-level** session entry to
`~/.local/share/wayland-sessions/sway.desktop`:

```ini
Exec=sway --unsupported-gpu
```

User-level is deliberate: editing `/usr/share/wayland-sessions/sway.desktop`
works but is **reverted on every sway package update**, bringing the
"unsupported GPU" refusal back after an upgrade.

Also make sure modesetting is on:

```sh
cat /etc/modprobe.d/nvidia-drm.conf      # options nvidia-drm modeset=1
# or kernel param: nvidia-drm.modeset=1
```

**No DPMS timer is configured on purpose.** Unattended GPU output power-off
can leave the display permanently black on `nvidia-drm` wake. Lock with
`Mod+L`; switch the monitor off manually with `Mod+Shift+O`.

## What gets installed

- **sway** (i3-compatible tiling Wayland compositor) + **autotiling**
  (sway's stand-in for niri's column layout; started/restarted by an
  `exec_always` line that uses `pkill -x`, since `pkill -f` matches its own
  shell command line and kills the daemon it just started)
- **waybar** — built locally from pinned upstream **0.16.0** plus
  `patches/waybar-workspace-strip.patch`. Installed to `~/.local/bin/waybar`
  and started through `launch.sh`. One customized bar (`config.sway`) serves
  both sway and niri: its module list carries `sway/*` and `niri/*` names, and
  each compositor renders its own set. Under sway the bar uses the stock
  `sway/workspaces` module, so the patch is not required for this branch.
- **dunst** (notifications, top-right) → `~/.config/dunst/dunstrc`
- **configs** → `~/.config/{sway,waybar,dunst,foot,sunsetr}` (existing files
  are backed up to `*.pre-install.<date>`)
- **session entry** → `~/.local/share/wayland-sessions/sway.desktop`
- **sunsetr** (blue-light filter, built via cargo) + the waybar `bluelight`
  toggle module
- **tools** → `~/.local/bin/` (`dfr-launch-or-focus-tui`, `dfr-tz-set`, …)
- **wallpaper** → `~/Pictures/`

## Sway helper scripts (`config/sway/`)

| script | keybind | purpose |
|---|---|---|
| `ws_toggle.py` | `Mod+1..0` | two-state workspace toggle (press again to go back) |
| `maximize_toggle.sh` | `Mod+M` | fill the work area, bar stays visible (floats + resizes to the usable rect) |
| `preset_width.sh` | `Mod+R` / `Mod+Shift+R` | cycle window width 100/66/50/33% |
| `app_switcher.sh` | `Mod+Shift+Tab` | wofi window list with workspace labels |
| `screenshot.sh` | `Print`, `Ctrl+Print`, `Alt+Print` | area / full / window → file + clipboard |
| `keybinds-help.sh` | `Mod+/` | floating cheat sheet parsed from the live config |
| `lock.sh` | `Mod+L` | grim capture + blur/dim → swaylock (auto-detects output) |
| `workspace_overview.py` | Arch launcher in the bar | full-screen layer-shell grid of all ten workspaces; click a tile or use 1–9 / 0 to switch. Esc closes it |

Two sway quirks these scripts work around, worth knowing if you edit them:

- **`auto_back_and_forth` is inert on sway 1.12** — the native bounce never
  fires, which is why `ws_toggle.py` exists.
- **Unquoted commas split config lines into separate commands**, so comma
  lists (e.g. `gnome-keyring-daemon --components=secrets,ssh,pkcs11`) must be
  quoted, and `for_window` rules use `;` not `,`.

## Distro support

`install.sh` detects pacman / dnf / yum / apt / zypper / brew.

- **Arch (primary target)**: everything is in the official repos except
  `bluetui`, `impala`, `lxpolkit` and `sunsetr`; the first three come from AUR
  via `yay`/`paru` if present, sunsetr builds via cargo.
- **Others**: sway, waybar, dunst, foot, grim/slurp and wofi are packaged
  nearly everywhere. `autotiling`, `keyd` and `lxpolkit` may be missing —
  `install.sh` warns rather than failing.

## Dependencies (manual list, for `--no-deps`)

Core: `sway foot wofi dunst grim slurp wl-clipboard swaylock imagemagick
brightnessctl jq swaybg gnome-keyring autotiling playerctl bluez
networkmanager keyd pavucontrol btop python-gobject gtk3 gtk-layer-shell cava`

GPU module: `nvidia-utils` (provides `nvidia-smi`). Without it the GPU module
renders nothing — it fails soft rather than erroring.

Waybar build: `meson ninja gtkmm3 gtk-layer-shell glib2 libpipewire jsoncpp
libnl libevdev libinput libjack wireplumber upower fmt spdlog libsystemd
libmpdclient dbusmenu-gtk3 git`

Bar font: `ttf-cascadia-mono-nerd` (CaskaydiaMono Nerd Font)

AUR extras: `bluetui impala lxpolkit`

Super-tap window list: `keyd` (`config/keyd/default.conf` — a bare Super tap
synthesizes Mod+Grave, which opens wofi's window list; install.sh sets it up
system-wide). Optional — Mod+Grave works without it.

## Bar modules

Left: **Arch launcher**, then **focused app name** only (`sway/window` with
`format: "{app_id}"`, so it reads `floorp`, `zcode`, … — never a window
title).

The launcher is the Arch logo as a **Nerd Font glyph** (`U+F303`, provided by
the bar's own CaskaydiaMono font) rather than an image file: no asset to ship,
no `image` module, and it stays sharp at any size. Clicking it opens
`sway/workspace_overview.py` — a layer-shell grid showing all ten workspaces
with the apps in each. Sway only renders the visible workspace, so real
thumbnails of hidden workspaces are not possible; app names are the honest
summary.

Centre: **SoundBar “Pulse” visualiser**, then the **static 10-workspace strip**.
`scripts/soundbar.py` (stdlib-only) runs `cava` on its own generated config and
streams one Pango glyph line per frame; an empty line on silence/mute plus
`hide-empty-text` (stock in waybar 0.16) makes the grey pill vanish entirely.
Tuning flags live in the module's `exec` string. `persistent-workspaces` makes waybar
render all ten positions even though sway destroys empty workspaces, so the
strip never changes width. It sits inside one rounded dark-grey capsule, with
three dot tiers: empty = dim, occupied = bright, focused = wide white pill.
Workspace names are sway's `1`..`10` (`Mod+0` selects the tenth).

Right: tray, blue-light, volume, Bluetooth, BT device batteries, network icon
+ rate, **CPU %**, **MEM %**, **CPU temp**, **GPU util / VRAM / GPU temp**,
battery, power menu, and the clock at the extreme right.

`scripts/gpu.sh` makes a single `nvidia-smi` call and parses it in pure bash
(2 forks instead of 7). Intervals are tuned to keep process churn low — the
busiest module (`netinfo.sh`) runs at 2s, not 1s.

## Notes

- The GTK settings (`--gtk`) reference the **Espectro** GTK3 theme and **Pop**
  icon theme, which are not vendored (large theme trees, distro-specific).
  Install them separately or GTK falls back to defaults.
- The configs contain absolute `/home/kk` paths; `install.sh` rewrites them to
  your `$HOME` at install time.
- Output name `HDMI-A-2` and scale `1.3333` are specific to the source
  machine's 4K monitor — adjust `output HDMI-A-2 scale ...` in
  `config/sway/config` for your display.
- `mpd`/`mpd-mpris` are **not** used on this branch (the service was disabled;
  the bar's mpd module is commented out with restore instructions). Use
  `playerctl` or any MPRIS player instead.
