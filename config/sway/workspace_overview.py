#!/usr/bin/python3
"""workspace_overview.py — visual overview of every workspace (sway or niri).

Opened by the Arch launcher in waybar. Renders a full-screen layer-shell
overlay with one tile per workspace (1..10), lists the apps in each, and
switches to the clicked workspace. The compositor is detected from
XDG_CURRENT_DESKTOP: sway talks swaymsg, niri talks `niri msg --json`.

Keyboard: arrows move a selection cursor across the 5x2 grid, Enter or Space
activates the selected tile, 1-9/0 jump straight to a workspace, and Esc (or
a click on the backdrop) closes the overlay without switching.

Why a list of app names instead of live thumbnails: the compositor only
renders the visible workspace, so `grim` cannot capture the hidden ones
(unlike GNOME, where every workspace stays rendered). App names are the
honest summary.
"""

import json
import os
import pathlib
import signal
import subprocess
import sys

import gi

gi.require_version("Gtk", "3.0")
# Pin Gdk too: without it PyGObject may resolve Gdk 4.0 (GtkLayerShell's
# typelib pulls GTK in), and the later Gdk 3.0 import then fails.
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell  # noqa: E402

# sway names workspaces "1".."10"; Mod+0 selects the tenth.
WORKSPACES = [str(n) for n in range(1, 11)]
MAX_APPS_SHOWN = 3
GRID_COLUMNS = 5
PID_FILE = pathlib.Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "workspace-overview.pid"

# Arrow keys move the selection cursor: Left/Right by one tile (wrapping
# within the row), Up/Down by one row (wrapping between rows).
ARROW_DELTAS = {
    Gdk.KEY_Left: (-1, 0),
    Gdk.KEY_Right: (1, 0),
    Gdk.KEY_Up: (0, -1),
    Gdk.KEY_Down: (0, 1),
}


def move_selection(index, keyval, count=len(WORKSPACES), columns=GRID_COLUMNS):
    """Return the tile index an arrow key moves to, or None if it is not an arrow.

    Wraps at every edge so the cursor can never leave the grid: Left from the
    first column lands on the last column of the same row, Down from the last
    row lands on the first. With a truncated final row, moves that would land
    past the last tile are ignored (the cursor stays put) rather than clamped,
    so repeated presses still wrap predictably.
    """
    delta = ARROW_DELTAS.get(keyval)
    if delta is None or count <= 0:
        return None
    dx, dy = delta
    row, col = divmod(min(index, count - 1), columns)
    if dx:
        col = (col + dx) % columns
    else:
        row = (row + dy) % (-(-count // columns))  # ceil: rows including a partial one
    new_index = row * columns + col
    return new_index if new_index < count else index


def toggle_existing():
    """Close the currently running overview; return whether one was found."""
    try:
        pid = int(PID_FILE.read_text().strip())
        cmdline = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes()
        if b"workspace_overview.py" not in cmdline:
            PID_FILE.unlink(missing_ok=True)
            return False
        # Remove the marker before terminating. SIGTERM skips Python's finally
        # block; removing it here prevents a stale PID from surviving a toggle.
        PID_FILE.unlink(missing_ok=True)
        os.kill(pid, signal.SIGTERM)
    except (OSError, ValueError):
        PID_FILE.unlink(missing_ok=True)
        return False
    return True


def claim_instance():
    """Record this process as the sole overview instance."""
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))


def release_instance():
    """Remove the PID marker only if it still belongs to this process."""
    try:
        if PID_FILE.read_text().strip() == str(os.getpid()):
            PID_FILE.unlink()
    except OSError:
        pass


def main_entry():
    if toggle_existing():
        return 0
    claim_instance()
    try:
        main()
    finally:
        release_instance()
    return 0


def collect_windows_sway(tree):
    """Map workspace name -> list of app labels (app_id, else XWayland class)."""
    found = {}

    def walk(node, workspace=None):
        node_type = node.get("type")
        if node_type == "workspace":
            workspace = node.get("name")
            found.setdefault(workspace, [])
        if node_type in ("con", "floating_con") and workspace is not None:
            props = node.get("window_properties") or {}
            app = node.get("app_id") or props.get("class") or node.get("class")
            if app:
                found[workspace].append(str(app))
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child, workspace)

    walk(tree or {})
    return found


class SwayBackend:
    """Sway IPC via swaymsg. Behaviour is unchanged from the pre-seam overlay."""

    def __init__(self, ws_json=None, tree_json=None):
        self._ws = ws_json
        self._tree = tree_json

    def _json(self, *args):
        out = subprocess.run(
            ["swaymsg", "-t", *args, "-r"],
            capture_output=True, text=True, check=True,
        ).stdout
        return json.loads(out)

    def workspaces(self):
        ws = self._ws if self._ws is not None else self._json("get_workspaces")
        return [{"name": str(w["name"]), "focused": bool(w.get("focused"))} for w in ws]

    def windows(self):
        tree = self._tree if self._tree is not None else self._json("get_tree")
        return collect_windows_sway(tree)

    def focus(self, name):
        # One argv element: swaymsg's getopt would otherwise swallow the flags.
        subprocess.run(
            ["swaymsg", f"workspace --no-auto-back-and-forth number {name}"],
            capture_output=True, check=False,
        )


class NiriBackend:
    """niri IPC via `niri msg --json`. Only works inside a niri session.

    Two schema details drive the code here (niri-ipc):
      - Workspace.name is Option<String>: an unnamed workspace must surface
        as its index, never as the string "None" (C1).
      - Window.workspace_id is Option<u64>: windows with no (or an unknown)
        workspace are skipped (C3).
    And `niri msg action focus-workspace <n>` parses an integer as an
    *index*, not a name, so a display name is resolved through the
    workspaces JSON first (C2).
    """

    def __init__(self, ws_json=None, win_json=None):
        self._ws = ws_json
        self._win = win_json

    def _json(self, what):
        out = subprocess.run(
            ["niri", "msg", "--json", what],
            capture_output=True, text=True, check=True,
        ).stdout
        return json.loads(out)

    def _workspaces_json(self):
        return self._ws if self._ws is not None else self._json("workspaces")

    @staticmethod
    def _display_name(workspace):
        # C1: Option<String> name; fall back to the numeric index.
        name = workspace.get("name")
        return str(name) if name is not None else str(workspace.get("idx"))

    def workspaces(self):
        return [{"name": self._display_name(w),
                 "focused": bool(w.get("is_focused"))}
                for w in self._workspaces_json()]

    def windows(self):
        ws = self._workspaces_json()
        wins = self._win if self._win is not None else self._json("windows")
        name_by_id = {w["id"]: self._display_name(w) for w in ws}
        # Sparse: only workspaces that actually hold windows get a key.
        found = {}
        for win in wins:
            # C3: skip workspace_id None/unknown.
            name = name_by_id.get(win.get("workspace_id"))
            if name is not None and win.get("app_id"):
                found.setdefault(name, []).append(win["app_id"])
        return found

    def index_for(self, name):
        """Resolve a grid display name to niri's numeric workspace index."""
        for w in self._workspaces_json():
            if self._display_name(w) == str(name):
                return int(w["idx"])
        return None

    def focus(self, name):
        # C2: niri parses an integer as an index, so send the resolved idx.
        # If the workspace was renamed/removed since the grid loaded, a bare
        # numeric fallback could focus a *different* workspace that now holds
        # that index — safer to do nothing than to jump to the wrong place.
        index = self.index_for(name)
        if index is None:
            return
        subprocess.run(
            ["niri", "msg", "action", "focus-workspace", str(index)],
            capture_output=True, check=False,
        )


def choose_backend(env):
    """niri session -> NiriBackend; anything else (sway, unset) -> SwayBackend."""
    if "niri" in env.get("XDG_CURRENT_DESKTOP", "").lower():
        return NiriBackend()
    return SwayBackend()


CSS = b"""
window { background-color: transparent; }
#overview-backdrop { background-color: rgba(0, 0, 0, 0.55); }

.tile {
  background-color: rgba(58, 58, 58, 0.94);
  border: 2px solid rgba(255, 255, 255, 0.06);
  border-radius: 14px;
  padding: 0;
  min-width: 190px;
  min-height: 132px;
}
.tile:hover { background-color: rgba(78, 78, 78, 0.97); }
.tile.occupied { background-color: rgba(74, 74, 74, 0.95); }
.tile.focused {
  background-color: rgba(255, 255, 255, 0.16);
  border-color: #ffffff;
}
.tile.selected {
  border-color: #1793d1;
  background-color: rgba(23, 147, 209, 0.28);
}

.tile .number {
  color: rgba(255, 255, 255, 0.88);
  font-size: 30px;
  font-weight: 700;
}
.tile.empty .number { color: rgba(255, 255, 255, 0.30); }

.tile .apps {
  color: rgba(255, 255, 255, 0.72);
  font-size: 11px;
}
.tile.empty .apps { color: rgba(255, 255, 255, 0.32); }
"""


def build_tile(number, apps, is_focused, backend, is_selected=False):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.set_valign(Gtk.Align.CENTER)
    box.set_halign(Gtk.Align.CENTER)

    num = Gtk.Label(label=number)
    num.get_style_context().add_class("number")
    box.pack_start(num, False, False, 0)

    if apps:
        shown = apps[:MAX_APPS_SHOWN]
        text = "\n".join(shown)
        if len(apps) > MAX_APPS_SHOWN:
            text += f"\n+{len(apps) - MAX_APPS_SHOWN} more"
    else:
        text = "empty"

    label = Gtk.Label(label=text)
    label.get_style_context().add_class("apps")
    label.set_justify(Gtk.Justification.CENTER)
    label.set_line_wrap(True)
    label.set_max_width_chars(20)
    box.pack_start(label, False, False, 0)

    button = Gtk.Button()
    button.add(box)
    context = button.get_style_context()
    context.add_class("tile")
    if apps:
        context.add_class("occupied")
    else:
        context.add_class("empty")
    if is_focused:
        context.add_class("focused")
    if is_selected:
        context.add_class("selected")
    button.connect("clicked", lambda *_: (backend.focus(number), Gtk.main_quit()))
    button.set_tooltip_text(f"Switch to workspace {number}")
    return button


def main():
    backend = choose_backend(os.environ)
    # Fetch workspaces and windows independently: if the larger get_tree /
    # windows payload fails (more likely on a busy session), we still keep
    # the valid focus info from get_workspaces. Each call falls back to
    # empty so the overlay stays dismissable rather than crashing.
    ipc_errors = (subprocess.CalledProcessError, json.JSONDecodeError, FileNotFoundError)
    try:
        workspaces = backend.workspaces()
    except ipc_errors:
        workspaces = []
    try:
        windows = backend.windows()
    except ipc_errors:
        windows = {}
    focused = next((w.get("name") for w in workspaces if w.get("focused")), None)

    window = Gtk.Window()
    window.set_decorated(False)
    window.set_resizable(False)
    window.set_can_focus(True)
    window.set_focus_on_map(True)
    window.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)

    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_namespace(window, "sway-overview")
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                 GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(window, edge, True)
    # Own the keyboard so Esc always works while the overlay is open.
    GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.EXCLUSIVE)
    GtkLayerShell.set_exclusive_zone(window, -1)

    # A plain Box, not an EventBox: EventBox owns a separate GdkWindow and
    # swallows button presses before the tile buttons can see them, which
    # makes every tile unclickable. A Box has no window, so clicks on tiles
    # reach the buttons and clicks on the backdrop bubble up to the window.
    backdrop = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    backdrop.set_name("overview-backdrop")

    grid = Gtk.Grid()
    grid.set_row_spacing(14)
    grid.set_column_spacing(14)
    grid.set_halign(Gtk.Align.CENTER)
    grid.set_valign(Gtk.Align.CENTER)

    for index, number in enumerate(WORKSPACES):
        apps = windows.get(number, [])
        tile = build_tile(number, apps, number == focused, backend,
                          is_selected=number == focused)
        grid.attach(tile, index % GRID_COLUMNS, index // GRID_COLUMNS, 1, 1)

    backdrop.add(grid)
    window.add(backdrop)

    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )

    # The arrow-key cursor. It starts on the focused workspace so the first
    # Enter re-enters where the user already is, and the first arrow moves
    # relative to what the overview shows as current.
    selection = {"index": WORKSPACES.index(focused) if focused in WORKSPACES else 0}

    def paint_selection(previous, current):
        for index in (previous, current):
            if index is None:
                continue
            context = grid.get_child_at(index % GRID_COLUMNS, index // GRID_COLUMNS) \
                .get_style_context()
            if index == current:
                context.add_class("selected")
            else:
                context.remove_class("selected")

    # The tiles were built before the cursor index was known (build_tile only
    # gets is_selected for the focused workspace). If nothing is focused — IPC
    # failure, or a non-grid workspace such as "chat" — no tile carries the
    # class, so seed it here. Otherwise Enter would act with no visible cursor.
    if focused not in WORKSPACES:
        paint_selection(None, selection["index"])

    def on_key_press(_widget, event):
        # Must return a bool: GTK treats None as "not handled" and may warn.
        if event.keyval == Gdk.KEY_Escape:
            Gtk.main_quit()
            return True
        # Gratuitous: usable if the user switches keyd to send Grave directly.
        # Sway normally intercepts Mod+Grave first, so the real toggle is the
        # PID check in main_entry().
        if event.keyval == Gdk.KEY_grave:
            Gtk.main_quit()
            return True
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            backend.focus(WORKSPACES[selection["index"]])
            Gtk.main_quit()
            return True
        target = move_selection(selection["index"], event.keyval)
        if target is not None:
            paint_selection(selection["index"], target)
            selection["index"] = target
            return True
        # Number shortcuts mirror sway's own binds: 1-9 pick that workspace,
        # 0 picks the tenth (Mod+0).
        char = Gdk.keyval_name(event.keyval) or ""
        if len(char) == 1 and char.isdigit():
            backend.focus("10" if char == "0" else char)
            Gtk.main_quit()
            return True
        return False

    def on_click(_widget, _event):
        # Only reached when a click missed every tile (tiles consume theirs).
        Gtk.main_quit()
        return True

    window.connect("key-press-event", on_key_press)
    window.connect("button-press-event", on_click)
    window.connect("map-event", lambda *_: (window.grab_focus(), False)[1])
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    sys.exit(main_entry())
