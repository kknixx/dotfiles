# Retire Scroll; port the sway look to niri

Date: 2026-11-29
Branch: `sway-ryzen` (Scroll work is already merged here; this reverses it)
Status: approved design, pending implementation plan

## Goal

1. Remove every Scroll artifact: config, session entry, installer steps,
   docs, and the `sway-scroll` package on the live machine. Sway stays as the
   only compositor the repo manages besides niri.
2. Make niri look and behave like the sway setup: one shared customized bar
   (static 10-dot workspace capsule, Arch launcher, focused app name, clock at
   the right), the same stock decorations (no gaps, no glow, no shadow, no
   rounded corners), and the same Python overview for both sessions.
3. Back up `~/.config/niri/config.kdl` before any edit.

## Verified facts (this session)

- `niri validate -c <file>` exits 0 on the live config: a real correctness gate.
- niri 26.04. Its config binds `Mod+Grave` to `toggle-overview`, and tapping
  Super already produces `Mod+Grave` via keyd. niri's overview therefore
  stays available natively.
- The Waybar build here ships `niri/workspaces` with `persistent-workspaces`
  and `hide-empty`, so the static 10-dot strip can be ported without a new
  mechanism.
- `niri/window` exists in the build, so the focused-app-name module has a
  niri equivalent.
- `workspace_overview.py` talks to sway only through `swaymsg`
  (`get_workspaces`, `get_tree`, `workspace ... number N`). Under niri it
  needs a backend; this is the one piece of real new code.
- niri IPC (`niri msg`) only connects inside a niri session (`NIRI_SOCKET`).
  Headless testing of the niri backend is therefore not possible; the niri
  backend is verified by its JSON shape (`niri msg --json`) at login, and its
  logic is unit-testable against captured JSON fixtures.

## Decisions (answered by the user)

- **One bar config for both sessions.** `config.niri` is replaced by the
  customized bar; `config.sway` is the same file, so `launch.sh` keeps a
  single entry point. The bar module names differ per session (niri vs sway),
  so the shared config uses the module that matches the running session, with
  the per-session modules selected by `launch.sh`, not by duplicated bars.
- **Overview under both sessions is the Python grid.** Super tap and the
  Arch launcher open the same overlay. The Python grid gets a niri backend.
- **Stock decorations.** Zero gaps, no struts, no focus-ring glow, no drop
  shadow, no corner radius or clipping. The plain 2px border stays, matching
  sway's `default_border pixel 2`.

## Scope

### 1. Remove Scroll (repo + live)

Repo, on `sway-ryzen`:
- Delete `config/scroll/`, `files/wayland-sessions/scroll.desktop`,
  `docs/superpowers/plans/2026-11-28-scroll-ryzen.md`,
  `docs/superpowers/specs/2026-11-28-scroll-ryzen-design.md`.
- `install.sh`: remove the `sway-scroll` AUR install, the `config/scroll`
  config-dir line, the scroll entry in the path-rewrite loop, the scroll
  session install, the scroll verify line, the scroll NVIDIA note, and the
  scroll Next-steps wording. Keep the sway session entry and sway config.
- `config/sway/keybinds-help.sh`: restore the sway-only config path (drop the
  scroll `case` arm).
- `config/waybar/launch.sh`: remove the `*scroll*` arm.
- `config/waybar/scripts/overview.sh`: removed. Callers use the Python grid
  directly (see section 3).
- `README.md`: remove the Scroll section.

Live machine (each destructive step confirmed first):
- Remove `~/.config/scroll/`, `~/.local/share/wayland-sessions/scroll.desktop`,
  and `~/.config/waybar/scripts/overview.sh`.
- Uninstall `sway-scroll` (`yay -R sway-scroll`). Removes `/usr/sbin/scroll`,
  `scrollmsg`, `scrollnag`.

### 2. Niri config (`~/.config/niri/config.kdl`, repo `config/niri/config.kdl`)

- Back up first: `config.kdl.bak.<YYYYMMDD-HHMMSS>` next to the live file.
  Existing `.bak` files are not touched.
- Layout block: `gaps 0`; remove `struts` (negative struts were there to
  hide the gaps); remove `focus-ring` glow; keep the plain border at 2px;
  remove `shadow`; remove the `geometry-corner-radius` / `clip-to-geometry`
  window rules so corners are square.
- Workspaces and window rules are kept as they are (they already match the
  sway `for_window` rules).
- Keybinds are kept niri-native (niri syntax), as they are today. Binds that
  rely on dropped tools are not added.
- `spawn-at-startup "/home/kk/.config/waybar/launch.sh"` is kept (single
  entry point).
- Validation: `niri validate -c` must exit 0 before the file is installed.

### 3. Overview (Python grid, both sessions)

`config/sway/workspace_overview.py` is generalised behind one small backend
interface:

- `backend.workspaces()` → list of `{name, focused}`
- `backend.windows()` → map of workspace name → app labels
- `backend.focus(name)` → switch to a workspace
- Two implementations: `SwayBackend` (today's `swaymsg` calls, unchanged
  behaviour) and `NiriBackend` (`niri msg --json workspaces` / `windows`,
  focus via `niri msg action focus-workspace <idx>`).
- The backend is chosen from `XDG_CURRENT_DESKTOP` (`niri` → NiriBackend,
  otherwise SwayBackend), matching the detection `launch.sh` uses.
- Rename: the file stays `workspace_overview.py` (keeps the existing bar and
  keybind references); its doc comment and PID-file name become
  compositor-neutral.
- The PID toggle, Esc, number keys, and click behaviour are unchanged.

Callers:
- Arch launcher `on-click`: `~/.config/sway/workspace_overview.py` (path
  unchanged, so the bar needs no path edit).
- Super tap under niri: niri's `Mod+Grave` is currently `toggle-overview`. It
  is changed to spawn the Python grid, so both sessions behave the same.
  This is a deliberate choice to honour "Python grid under both"; niri's
  native overview remains reachable via `niri msg action toggle-overview`.
- Super tap under sway: already the Python grid (unchanged).

### 4. Bar: one shared customized config

- `config/waybar/config.sway` becomes the single bar for both sessions. Its
  content is kept as it is (the workspace capsule, the Arch launcher, the app
  name, the clock, the right-side modules).
- niri-specific module names are supplied in the same file, so the bar works
  under both compositors:
  - `sway/workspaces` (sway) and `niri/workspaces` (niri) with the same
    `persistent-workspaces` 1..10 keys and the same click handlers.
  - `sway/window` (sway) and `niri/window` (niri), both showing `{app_id}`.
- waybar tolerates a module that is absent in a session, so one file serves
  both. This is verified in the plan with a live niri check at login.
- `config/waybar/config.niri` is removed (replaced by the shared file).
  Its current backup is kept by the install (`*.pre-install.<date>`).
- `launch.sh` keeps its detection; both `niri` and `sway` map to the same
  config file.
- The CSS (`style.css`) already targets `#workspaces button`, `.focused`,
  `.empty`; niri uses `.active` and `.focused`, both already styled.

### 5. Live deploy and verification

- `niri validate -c` on the new config before copying it live.
- `sway -C` and the bar JSON check on the sway side.
- Waybar restarted through `launch.sh` under the running sway session; one
  instance, and the bar renders (smoke test by screenshot).
- The niri backend and niri bar are verified at the user's next niri login:
  the grid shows the 10 workspaces, and the bar shows the capsule. The plan
  states this explicitly as a first-login check, as the Scroll work did.

## Error handling and rollback

- Config: the `.bak` file restores niri exactly (`cp` back, then `niri
  validate`).
- Bar: if the shared bar misbehaves under a session, `launch.sh` can point
  that session back at the previous config; the old `config.niri` is kept in
  `*.pre-install.<date>` until the first-login check passes.
- Overview backend: an unrecognised compositor falls back to SwayBackend,
  matching today's behaviour, so nothing regresses under sway.
- The scroll removal is reversible from git (the Scroll commits stay in
  history; only the tree changes).

## What does not change

Sway config and sway helper scripts (except the keybinds-help path revert),
dunst, foot, keyd, sunsetr, GTK, wallpaper, the niri keybind set, ws_toggle,
lock, screenshots, the bar's modules and styling (only the per-session module
names change), the PID toggle, and the sway session entry.

## Open risks (stated, not hidden)

- The niri backend is only checkable at login (niri IPC needs a session).
  The plan keeps its logic small and verifies its parsing against captured
  JSON fixtures.
- One shared bar relies on waybar ignoring modules absent in the running
  session. This is the expected behaviour but is verified live, not headless.
- `sway-scroll` uninstall touches the system package set; it is run only
  after explicit confirmation.
