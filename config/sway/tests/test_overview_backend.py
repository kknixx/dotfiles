"""Backend seam for workspace_overview.py — no compositor required.

Run: /usr/bin/python3 -m unittest config/sway/tests/test_overview_backend.py -v
"""
import json
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
FIX = HERE / "fixtures"

import workspace_overview as wo  # noqa: E402


def load(name):
    return json.loads((FIX / name).read_text())


class NiriBackendTests(unittest.TestCase):
    def test_workspaces_mapped_to_name_and_focus(self):
        b = wo.NiriBackend(
            ws_json=load("niri_workspaces.json"), win_json=load("niri_windows.json"))
        ws = {w["name"]: w["focused"] for w in b.workspaces()}
        # Workspace idx 4 has name null; it must surface as its index, "4".
        self.assertEqual(ws, {"1": False, "2": False, "3": True, "4": False})

    def test_null_workspace_name_falls_back_to_index(self):
        # C1: niri-ipc Workspace.name is Option<String>; never emit "None".
        b = wo.NiriBackend(ws_json=load("niri_workspaces.json"), win_json=[])
        names = [w["name"] for w in b.workspaces()]
        self.assertEqual(names, ["1", "2", "3", "4"])
        self.assertNotIn("None", names)

    def test_windows_grouped_by_workspace_name(self):
        b = wo.NiriBackend(
            ws_json=load("niri_workspaces.json"), win_json=load("niri_windows.json"))
        self.assertEqual(b.windows(), {"2": ["floorp"], "3": ["foot"]})

    def test_window_with_null_or_unknown_workspace_id_is_skipped(self):
        # C3: niri-ipc Window.workspace_id is Option<u64>.
        b = wo.NiriBackend(
            ws_json=load("niri_workspaces.json"),
            win_json=[
                {"id": 13, "title": "orphan", "app_id": "ghost", "workspace_id": None},
                {"id": 14, "title": "lost", "app_id": "lostapp", "workspace_id": 99},
                {"id": 12, "title": "term", "app_id": "foot", "workspace_id": 3},
            ])
        self.assertEqual(b.windows(), {"3": ["foot"]})

    def test_index_for_resolves_display_name_to_index(self):
        # C2: niri parses an integer focus reference as an *index*, so a
        # display name must be resolved through the workspaces JSON.
        b = wo.NiriBackend(ws_json=load("niri_workspaces.json"), win_json=[])
        self.assertEqual(b.index_for("2"), 2)
        self.assertEqual(b.index_for("3"), 3)
        self.assertEqual(b.index_for("4"), 4)  # null-named workspace, idx 4
        self.assertIsNone(b.index_for("99"))

    def test_focus_sends_resolved_index(self):
        # C2: focus-workspace must receive the workspace's idx, not its name.
        b = wo.NiriBackend(ws_json=load("niri_workspaces.json"), win_json=[])
        with mock.patch.object(wo.subprocess, "run") as run:
            b.focus("3")
        self.assertEqual(
            run.call_args.args[0],
            ["niri", "msg", "action", "focus-workspace", "3"])
        self.assertEqual(run.call_args.args[0][-1], "3")

    def test_focus_does_nothing_for_unknown_name(self):
        # No numeric fallback: an unknown name must be a no-op, not a guess
        # that could focus a different workspace holding that index.
        b = wo.NiriBackend(ws_json=load("niri_workspaces.json"), win_json=[])
        with mock.patch.object(wo.subprocess, "run") as run:
            b.focus("99")
        run.assert_not_called()


class SwayBackendTests(unittest.TestCase):
    def test_workspaces_and_focus(self):
        b = wo.SwayBackend(
            ws_json=load("sway_workspaces.json"), tree_json=load("sway_tree.json"))
        ws = {w["name"]: w["focused"] for w in b.workspaces()}
        self.assertEqual(ws, {"2": False, "5": True})

    def test_windows_app_ids_by_workspace(self):
        b = wo.SwayBackend(
            ws_json=load("sway_workspaces.json"), tree_json=load("sway_tree.json"))
        self.assertEqual(b.windows(), {"2": ["floorp"], "5": ["zcode"]})

    def test_focus_uses_sways_own_command(self):
        # Unchanged from the pre-seam overlay: a single argv element, or
        # swaymsg's getopt swallows the flags.
        b = wo.SwayBackend(ws_json=[], tree_json={})
        with mock.patch.object(wo.subprocess, "run") as run:
            b.focus("3")
        self.assertEqual(
            run.call_args.args[0],
            ["swaymsg", "workspace --no-auto-back-and-forth number 3"])


class ChooseBackendTests(unittest.TestCase):
    def test_niri_session_selects_niri(self):
        self.assertIsInstance(wo.choose_backend({"XDG_CURRENT_DESKTOP": "niri"}), wo.NiriBackend)
        self.assertIsInstance(
            wo.choose_backend({"XDG_CURRENT_DESKTOP": "niri:GNOME"}), wo.NiriBackend)

    def test_sway_and_unset_select_sway(self):
        self.assertIsInstance(wo.choose_backend({"XDG_CURRENT_DESKTOP": "sway:wlroots"}), wo.SwayBackend)
        self.assertIsInstance(wo.choose_backend({}), wo.SwayBackend)


if __name__ == "__main__":
    unittest.main()
