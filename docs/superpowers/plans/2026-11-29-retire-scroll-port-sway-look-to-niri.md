# Retire Scroll; port the sway look to niri — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove all Scroll artifacts, keep sway as the managed fallback, and make niri match the sway look: one shared customized bar, the Python overview under both sessions (with a niri backend), and stock decorations (no gaps, glow, shadow, or rounded corners).

**Architecture:** The live `~/.config/niri/config.kdl` is the source of truth; the repo copy is reconciled to it before any edit, and a timestamped backup is taken first. `config/waybar/config.sway` becomes the single bar for both compositors (sway and niri module names both present; each session ignores the other's). `workspace_overview.py` gains a small backend seam: `SwayBackend` (unchanged behaviour) and `NiriBackend` (niri JSON IPC), selected by `XDG_CURRENT_DESKTOP`.

**Tech Stack:** niri 26.04 (`niri validate`, `niri msg --json`), sway 1.12 (`sway -C`, `swaymsg`), Waybar 0.16 ampersand build, Python 3 + PyGObject/GtkLayerShell, POSIX sh, systemd user session, AUR (`yay -R`).

**Spec:** `docs/superpowers/specs/2026-11-29-retire-scroll-port-sway-look-to-niri-design.md` (read together with this plan; the spec carries the verified facts).

## Global Constraints

- Branch: all work on `sway-ryzen` (the Scroll work is already merged here). Never commit to `main`.
- Backup before any niri edit: `~/.config/niri/config.kdl.bak.<YYYYMMDD-HHMMSS>`. Existing `.bak*` files are never touched.
- Every niri change must pass `niri validate -c <file>` (exit 0) BEFORE it is copied to `~/.config/niri/`.
- Every sway change must pass `sway -c config/sway/config -C` (exit 0).
- Destructive live actions require explicit user confirmation before running: `yay -R sway-scroll`, and deleting `~/.config/scroll/`, `scroll.desktop`, `overview.sh` from the live machine.
- The live niri config is the source of truth; never overwrite it with the repo copy without first reconciling (Task 1).
- Keep the niri daemon-visible behaviour unchanged except where the spec says: the cairo-dock, dock bridges, ws_follow, lock, and every existing niri keybind stay.
- No secrets, no `*.bak`/`__pycache__` committed (`.gitignore` covers these; check `git status` before every commit).
- POSIX `sh` for shell scripts (`#!/bin/sh`), `bash -n`/`sh -n` before commit.
- Visual confirmation of niri's bar and grid happens at the user's next niri login; headless niri is not possible (niri IPC needs a session). Do not claim visual verification from static checks.

---

### Task 1: Reconcile the repo niri config to the live config

**Files:**
- Modify: `config/niri/config.kdl` (replace with the live content, after backup)

**Interfaces:**
- Consumes: `~/.config/niri/config.kdl` (live, source of truth).
- Produces: `config/niri/config.kdl` byte-identical to the live file at the start of this plan, so later tasks edit one agreed baseline.

- [ ] **Step 1: Back up the live niri config**

```bash
TS=$(date +%Y%m%d-%H%M%S)
cp -a /home/kk/.config/niri/config.kdl /home/kk/.config/niri/config.kdl.bak.$TS
ls -l /home/kk/.config/niri/config.kdl.bak.$TS
```

Expected: the backup exists and `cmp` against the live file is identical:

```bash
cmp /home/kk/.config/niri/config.kdl /home/kk/.config/niri/config.kdl.bak.$TS && echo identical
```

- [ ] **Step 2: Validate the live file is the baseline**

```bash
niri validate -c /home/kk/.config/niri/config.kdl; echo "exit $?"
```

Expected: `config is valid`, exit 0.

- [ ] **Step 3: Copy live → repo and confirm**

```bash
cp /home/kk/.config/niri/config.kdl /home/kk/dotfiles-repo/config/niri/config.kdl
cmp /home/kk/.config/niri/config.kdl /home/kk/dotfiles-repo/config/niri/config.kdl && echo "repo now matches live"
```

- [ ] **Step 4: Commit the reconciliation**

```bash
cd /home/kk/dotfiles-repo
git add config/niri/config.kdl
git commit -m "chore(niri): reconcile repo config to the live config (cairo-dock, bridges, ghostty)"
```

---

### Task 2: Remove Scroll from the repo

**Files:**
- Delete: `config/scroll/config`, `files/wayland-sessions/scroll.desktop`, `docs/superpowers/plans/2026-11-28-scroll-ryzen.md`, `docs/superpowers/specs/2026-11-28-scroll-ryzen-design.md`, `config/waybar/scripts/overview.sh`
- Modify: `install.sh`, `config/waybar/launch.sh`, `config/sway/keybinds-help.sh`, `README.md`, `config/waybar/config.sway` (on-click path), `config/waybar/config.sway` comment block

**Interfaces:**
- Consumes: the scroll artifacts listed in the spec, section 1.
- Produces: a tree with no scroll references. `workspace_overview.py` is the only overview entry point (Task 4 makes it compositor-neutral).

- [ ] **Step 1: Confirm the scroll references to remove**

```bash
cd /home/kk/dotfiles-repo
grep -rnE 'scroll|Scroll' --include='*' -l . | grep -vE '^./(\.git|\.superpowers)/' | sort
```

Expected: the file list matches the Files section above (plus `docs/superpowers/*scroll*`). If a file not listed appears, STOP and report it.

- [ ] **Step 2: Delete the scroll-only files**

```bash
cd /home/kk/dotfiles-repo
git rm -q config/scroll/config files/wayland-sessions/scroll.desktop \
  docs/superpowers/plans/2026-11-28-scroll-ryzen.md \
  docs/superpowers/specs/2026-11-28-scroll-ryzen-design.md \
  config/waybar/scripts/overview.sh
ls config/scroll 2>&1 | head -1
```

Expected: `ls` reports no such directory (git removes the empty dir).

- [ ] **Step 3: install.sh — remove the scroll steps**

Edit `install.sh` and remove exactly these:
- The pacman block comment + `aur_install sway-scroll` (lines `# Scroll compositor ...` / `# the fallback session...` / `aur_install sway-scroll`). Keep `aur_install bluetui impala lxpolkit`.
- The line `install_config_dir "$REPO_DIR/config/scroll"  "$TARGET_HOME/.config/scroll"`.
- `"$TARGET_HOME/.config/scroll"` from the path-rewrite `for d in ...` loop.
- The `scroll.desktop` `install -Dm644` line and its `echo` lines; keep the sway `install` and `echo`. Restore the session log wording to `log "6/7 Installing sway session entry (--unsupported-gpu for NVIDIA)"`.
- In the verify section, the `command -v scroll ...` line.
- In the Next steps block, the item-1 text becomes `1. Log out and pick "Sway" at your login manager (GDM/SDDM).` followed by `   The entry passes --unsupported-gpu for NVIDIA.`
- In the NVIDIA notes block, remove the `- Scroll does NOT need --unsupported-gpu` bullet.

Validate and dry-run:

```bash
bash -n install.sh && echo "syntax OK"
grep -nE 'scroll|Scroll' install.sh || echo "no scroll refs in install.sh"
rm -rf /tmp/unscroll-home && mkdir -p /tmp/unscroll-home
./install.sh --no-deps --home /tmp/unscroll-home >/tmp/unscroll-install.log 2>&1; echo "dry-run exit $?"
test ! -e /tmp/unscroll-home/.config/scroll && echo "no scroll config installed"
test ! -e /tmp/unscroll-home/.local/share/wayland-sessions/scroll.desktop && echo "no scroll session installed"
test -e /tmp/unscroll-home/.local/share/wayland-sessions/sway.desktop && echo "sway session kept"
```

Expected: exit 0; the three `test` lines print.

- [ ] **Step 4: launch.sh — remove the scroll arm**

Delete the line `        *scroll*)   echo sway;     return ;;` from `config/waybar/launch.sh`.

```bash
sh -n config/waybar/launch.sh && echo "launch.sh syntax OK"
grep -c scroll config/waybar/launch.sh   # expect 0
```

- [ ] **Step 5: keybinds-help.sh — revert to sway-only config path**

In `config/sway/keybinds-help.sh`, replace the three-line detection block (the `# Parse the config of the session...` comment, the `case "${XDG_CURRENT_DESKTOP:-}"` block with `*scroll*` and `*)` arms) with the original single line: `conf="$HOME/.config/sway/config"`, and make the grep read `"$conf"`. Remove the scroll arm only.

```bash
sh -n config/sway/keybinds-help.sh && echo "keybinds-help syntax OK"
grep -c scroll config/sway/keybinds-help.sh   # expect 0
```

- [ ] **Step 6: config.sway — point the Arch launcher back at the Python grid**

In `config/waybar/config.sway`, change the `custom/arch` `on-click` value from `/home/kk/.config/waybar/scripts/overview.sh` to `/home/kk/.config/sway/workspace_overview.py`. Replace the comment block above `custom/arch` that describes the dispatcher with: `// Click opens the workspace overview (config/sway/workspace_overview.py), the same under sway and niri.`

```bash
python3 -c "
import json
raw=open('config/waybar/config.sway',encoding='utf-8').read()
s='\n'.join(l for l in raw.splitlines() if not l.lstrip().startswith('//'))
c=json.loads(s)
assert c['custom/arch']['on-click']=='/home/kk/.config/sway/workspace_overview.py', c['custom/arch']['on-click']
print('arch on-click OK')
"
grep -c overview.sh config/waybar/config.sway   # expect 0
```

- [ ] **Step 7: README — remove the Scroll section**

Delete the README section that starts at `## Scroll session (branch \`scroll-ryzen\`)` through the end of its animations paragraph (up to, not including, the next `##` heading). Also remove any `workspace_overview.py`/overview row that mentions scroll.

```bash
grep -niE 'scroll' README.md || echo "README clean of scroll"
```

- [ ] **Step 8: Validate and commit**

```bash
cd /home/kk/dotfiles-repo
sway -c config/sway/config -C >/dev/null 2>&1; echo "sway -C: $?"
bash -n install.sh && sh -n config/waybar/launch.sh && sh -n config/sway/keybinds-help.sh && echo "scripts OK"
git add -A
git status --porcelain
git commit -m "chore: retire the scroll compositor (configs, session, installer, docs, overview dispatcher)"
```

Expected: `sway -C: 0`; `scripts OK`; the status list shows only the expected files.

---

### Task 3: Niri config — stock decorations

**Files:**
- Modify: `config/niri/config.kdl` (and the live copy in Task 6)

**Interfaces:**
- Consumes: the reconciled repo config (Task 1).
- Produces: a niri config with zero gaps, no struts, no focus-ring glow, no shadow, no corner radius or clipping, and the plain 2px border kept.

**Coupling to check:** the cairo-dock comments state its exclusive zone is tuned against niri's `struts`. Removing struts changes where tiles start relative to the dock. This task must NOT touch the dock; it only changes the layout block and the window rules. The dock is re-checked live in Task 6.

- [ ] **Step 1: Write the failing check first**

```bash
cat > /tmp/niri-stock-check.sh <<'EOF'
#!/bin/sh
# Fails unless the niri config has stock (sway-like) decorations.
f=/home/kk/dotfiles-repo/config/niri/config.kdl
fail=0
no()  { if grep -qE "$2" "$f"; then echo "FAIL: $1"; fail=1; else echo "ok: $1"; fi; }
yes() { if grep -qE "$2" "$f"; then echo "ok: $1"; else echo "FAIL: $1"; fail=1; fi; }
no  "no gaps 2"                 'gaps 2'
yes "gaps 0"                    'gaps 0'
no  "no struts"                 '^[[:space:]]*struts[[:space:]]*\{'
no  "no shadow block"           '^[[:space:]]*shadow[[:space:]]*\{'
yes "border kept at 2"          'width 2'
no  "no corner radius rule"     'geometry-corner-radius'
no  "no clip-to-geometry"       'clip-to-geometry'
exit "$fail"
EOF
chmod +x /tmp/niri-stock-check.sh
/tmp/niri-stock-check.sh; echo "exit $?"
```

Expected: FAIL lines and exit 1 (the config still has the fancy decorations).

- [ ] **Step 2: Apply the stock decorations to the repo config**

In `config/niri/config.kdl`:
- In the `layout { ... }` block: change `gaps 2` to `gaps 0`; delete the whole `struts { ... }` block and its two comment lines; delete the whole `shadow { ... }` block and its comment; keep `focus-ring { off }` and keep `border { width 2 ... }` as-is.
- Delete the comment line `// Layout: 2px gaps + 2px cyber-pink border + pink glow on focus` and replace it with `// Layout: stock sway-like — zero gaps, plain 2px border, no glow or shadow.`
- Delete the two `window-rule` blocks that set `geometry-corner-radius` / `clip-to-geometry`, and their preceding comment block (the "State-dependent corner radius" comment).

- [ ] **Step 3: Verify the check passes and niri accepts the config**

```bash
/tmp/niri-stock-check.sh; echo "exit $?"
niri validate -c /home/kk/dotfiles-repo/config/niri/config.kdl; echo "niri validate exit $?"
```

Expected: check exit 0; `niri validate` exit 0. If `niri validate` rejects a removed block that another rule references, fix that reference minimally and report it.

- [ ] **Step 4: Commit**

```bash
cd /home/kk/dotfiles-repo
git add config/niri/config.kdl
git commit -m "feat(niri): stock sway-like decorations (zero gaps, no struts/glow/shadow/corner radius)"
```

---

### Task 4: Overview backend seam (Python grid, sway + niri)

**Files:**
- Modify: `config/sway/workspace_overview.py`
- Create: `config/sway/tests/test_overview_backend.py` (fixture-driven, no compositor needed)
- Create: `config/sway/tests/fixtures/niri_workspaces.json`, `niri_windows.json`, `sway_workspaces.json`, `sway_tree.json`

**Interfaces:**
- Produces: `workspace_overview.py` exposes `choose_backend(env) -> Backend`; `Backend` has `workspaces() -> list[dict{name, focused}]`, `windows() -> dict[str, list[str]]`, `focus(name: str) -> None`. `SwayBackend` keeps today's `swaymsg` calls. `NiriBackend` uses `niri msg --json workspaces|windows` and `niri msg action focus-workspace <idx>`.
- The PID toggle, Esc, number keys, and click remain unchanged. Only the data source changes.

- [ ] **Step 1: Capture the JSON fixtures (failing-test input)**

Fixtures must match the real shapes. Create `config/sway/tests/fixtures/niri_workspaces.json`:

```json
[
  {"id": 1, "idx": 1, "name": "1", "output": "HDMI-A-2", "is_active": false, "is_focused": false, "active_window_id": null},
  {"id": 2, "idx": 2, "name": "2", "output": "HDMI-A-2", "is_active": false, "is_focused": false, "active_window_id": 11},
  {"id": 3, "idx": 3, "name": "3", "output": "HDMI-A-2", "is_active": true, "is_focused": true, "active_window_id": 12}
]
```

Create `config/sway/tests/fixtures/niri_windows.json`:

```json
[
  {"id": 11, "title": "Inbox", "app_id": "floorp", "workspace_id": 2},
  {"id": 12, "title": "term", "app_id": "foot", "workspace_id": 3}
]
```

Create `config/sway/tests/fixtures/sway_workspaces.json`:

```json
[
  {"num": 2, "name": "2", "focused": false, "visible": false, "output": "HDMI-A-2"},
  {"num": 5, "name": "5", "focused": true, "visible": true, "output": "HDMI-A-2"}
]
```

Create `config/sway/tests/fixtures/sway_tree.json` (minimal, shape-faithful):

```json
{"type": "root", "nodes": [{"type": "output", "name": "HDMI-A-2", "nodes": [
  {"type": "workspace", "name": "2", "nodes": [{"type": "con", "id": 21, "app_id": "floorp", "name": "Inbox", "nodes": [], "floating_nodes": []}], "floating_nodes": []},
  {"type": "workspace", "name": "5", "nodes": [{"type": "con", "id": 51, "app_id": "zcode", "name": "chat", "nodes": [], "floating_nodes": []}], "floating_nodes": []}
], "floating_nodes": []}], "floating_nodes": []}
```

- [ ] **Step 2: Write the failing test**

Create `config/sway/tests/test_overview_backend.py`:

```python
"""Backend seam for workspace_overview.py — no compositor required.

Run: python3 -m unittest config/sway/tests/test_overview_backend.py
"""
import json
import pathlib
import sys
import unittest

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
        self.assertEqual(ws, {"1": False, "2": False, "3": True})

    def test_windows_grouped_by_workspace_name(self):
        b = wo.NiriBackend(
            ws_json=load("niri_workspaces.json"), win_json=load("niri_windows.json"))
        self.assertEqual(b.windows(), {"2": ["floorp"], "3": ["foot"]})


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


class ChooseBackendTests(unittest.TestCase):
    def test_niri_session_selects_niri(self):
        self.assertIsInstance(wo.choose_backend({"XDG_CURRENT_DESKTOP": "niri"}), wo.NiriBackend)

    def test_sway_and_unset_select_sway(self):
        self.assertIsInstance(wo.choose_backend({"XDG_CURRENT_DESKTOP": "sway:wlroots"}), wo.SwayBackend)
        self.assertIsInstance(wo.choose_backend({}), wo.SwayBackend)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: Run the test to verify it fails**

```bash
cd /home/kk/dotfiles-repo && python3 -m unittest config/sway/tests/test_overview_backend.py 2>&1 | tail -5
```

Expected: FAIL / ERROR (`choose_backend`, `NiriBackend`, `SwayBackend` do not exist yet).

- [ ] **Step 4: Implement the backend seam in `workspace_overview.py`**

Refactor so the GTK code calls only `backend`. Add (module level):

```python
import json
import subprocess


class SwayBackend:
    """Sway IPC via swaymsg. Behaviour is unchanged from the pre-seam overlay."""

    def __init__(self, ws_json=None, tree_json=None):
        self._ws = ws_json
        self._tree = tree_json

    def _json(self, *args):
        out = subprocess.run(["swaymsg", "-t", *args, "-r"],
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def workspaces(self):
        ws = self._ws if self._ws is not None else self._json("get_workspaces")
        return [{"name": str(w["name"]), "focused": bool(w.get("focused"))} for w in ws]

    def windows(self):
        tree = self._tree if self._tree is not None else self._json("get_tree")
        return collect_windows_sway(tree)

    def focus(self, name):
        # One argv element: swaymsg's getopt would otherwise swallow the flags.
        subprocess.run(["swaymsg", f"workspace --no-auto-back-and-forth number {name}"],
                       capture_output=True, check=False)


class NiriBackend:
    """niri IPC via `niri msg --json`. Only works inside a niri session."""

    def __init__(self, ws_json=None, win_json=None):
        self._ws = ws_json
        self._win = win_json

    def _json(self, what):
        out = subprocess.run(["niri", "msg", "--json", what],
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def workspaces(self):
        ws = self._ws if self._ws is not None else self._json("workspaces")
        return [{"name": str(w["name"]), "focused": bool(w.get("is_focused"))} for w in ws]

    def windows(self):
        wins = self._win if self._win is not None else self._json("windows")
        ws = self._ws if self._ws is not None else self._json("workspaces")
        name_by_id = {w["id"]: str(w["name"]) for w in ws}
        found = {str(w["name"]): [] for w in ws}
        for win in wins:
            name = name_by_id.get(win.get("workspace_id"))
            if name is not None and win.get("app_id"):
                found[name].append(win["app_id"])
        return found

    def focus(self, name):
        # niri addresses workspaces by index; the grid tiles are the 1..10 names.
        subprocess.run(["niri", "msg", "action", "focus-workspace", str(name)],
                       capture_output=True, check=False)


def collect_windows_sway(tree):
    """Map workspace name -> list of app_id labels from a sway get_tree."""
    found = {}

    def walk(node, workspace=None):
        if node.get("type") == "workspace":
            workspace = node.get("name")
            found.setdefault(workspace, [])
        if node.get("type") in ("con", "floating_con") and workspace is not None:
            app = node.get("app_id") or (node.get("window_properties") or {}).get("class")
            if app:
                found[workspace].append(str(app))
        for key in ("nodes", "floating_nodes"):
            for child in node.get(key) or []:
                walk(child, workspace)

    walk(tree or {})
    return found


def choose_backend(env):
    """niri session -> NiriBackend; anything else (sway, unset) -> SwayBackend."""
    if "niri" in env.get("XDG_CURRENT_DESKTOP", "").lower():
        return NiriBackend()
    return SwayBackend()
```

Then in `main()`, replace the direct `sway_json`/`collect_windows`/`switch_to` calls with `backend = choose_backend(os.environ)` and `backend.workspaces()`, `backend.windows()`, `backend.focus(target)`. Delete the old `sway_json`, `collect_windows`, `switch_to` functions once nothing calls them. Update the module docstring from "every sway workspace" to "every workspace (sway or niri)". Rename the PID file default from `sway-workspace-overview.pid` to `workspace-overview.pid`.

- [ ] **Step 5: Run the tests to verify they pass**

```bash
cd /home/kk/dotfiles-repo && python3 -m unittest config/sway/tests/test_overview_backend.py -v 2>&1 | tail -12
```

Expected: all tests pass (`OK`).

- [ ] **Step 6: Commit**

```bash
cd /home/kk/dotfiles-repo
/usr/bin/python3 -m py_compile config/sway/workspace_overview.py && rm -rf config/sway/__pycache__ config/sway/tests/__pycache__
git add config/sway/workspace_overview.py config/sway/tests/
git commit -m "feat(overview): compositor backend seam — sway (unchanged) + niri (JSON IPC)"
```

---

### Task 5: One shared bar config for sway and niri

**Files:**
- Modify: `config/waybar/config.sway` (add niri module names, keep sway's)
- Delete: `config/waybar/config.niri`
- Modify: `config/waybar/launch.sh` (both niri and sway map to `config.sway`)

**Interfaces:**
- Consumes: the current `config.sway` (the customized bar).
- Produces: one bar file that both compositors load. Each session uses the module names it provides.

**Module plan:** the bar's `modules-left` lists `custom/arch`, then `sway/window`, and `niri/window`. `modules-center` lists `sway/workspaces` and `niri/workspaces` in the same position. Waybar ignores a module that the running compositor does not provide, so each session shows only its own. This must be verified live (Task 6), not assumed.

- [ ] **Step 1: Write the failing check (bar JSON)**

```bash
cat > /tmp/shared-bar-check.py <<'EOF'
import json, sys
raw = open('/home/kk/dotfiles-repo/config/waybar/config.sway', encoding='utf-8').read()
c = json.loads('\n'.join(l for l in raw.splitlines() if not l.lstrip().startswith('//')))
left, center = c['modules-left'], c['modules-center']
fails = []
if 'niri/window' not in left: fails.append('niri/window missing from modules-left')
if 'niri/workspaces' not in center: fails.append('niri/workspaces missing from modules-center')
if 'sway/workspaces' not in center: fails.append('sway/workspaces missing (must stay)')
if 'niri/workspaces' not in c: fails.append('niri/workspaces config block missing')
if 'niri/window' not in c: fails.append('niri/window config block missing')
print('\n'.join(fails) or 'shared bar OK')
sys.exit(1 if fails else 0)
EOF
python3 /tmp/shared-bar-check.py; echo "exit $?"
```

Expected: fails, exit 1.

- [ ] **Step 2: Add the niri modules to `config.sway`**

- `modules-left`: `["custom/arch", "sway/window", "niri/window"]`.
- `modules-center`: `["sway/workspaces", "niri/workspaces"]`.
- Add a `"niri/workspaces"` block that mirrors `"sway/workspaces"` exactly (same `persistent-workspaces` 1..10 keys, same `format` `""`, same click handlers, `"on-click": "activate"`, `"on-click-right"`, `"on-click-middle"`).
- Add a `"niri/window"` block that mirrors `"sway/window"` (`"format": "{}"`... use the same `{app_id}` display, `max-length` 24, `tooltip` false).
- Keep the comments that explain the Arch launcher and the static strip; add one line: `// Shared bar: sway/* modules show under sway, niri/* under niri.`

- [ ] **Step 3: Remove `config.niri` and point `launch.sh` at the shared file**

```bash
cd /home/kk/dotfiles-repo && git rm -q config/waybar/config.niri
```

In `config/waybar/launch.sh`, the session-to-config mapping must produce `sway` for both `niri` and `sway` (so `CONF` is `config.sway`). Change the `niri` arm to `echo sway; return ;;` (keep the detection order). Also change the niri branch of the socket probe to `echo sway`.

- [ ] **Step 4: Validate**

```bash
python3 /tmp/shared-bar-check.py; echo "exit $?"
sh -n config/waybar/launch.sh && echo "launch.sh OK"
grep -n 'config.niri' config/waybar/launch.sh || echo "no config.niri reference"
```

Expected: `shared bar OK`, exit 0; `launch.sh OK`; no `config.niri` reference.

- [ ] **Step 5: Commit**

```bash
cd /home/kk/dotfiles-repo
git add config/waybar/config.sway config/waybar/launch.sh
git commit -m "feat(waybar): one shared customized bar for sway and niri (config.niri retired)"
```

---

### Task 6: Live deploy, backup, and verification

**Files (live, not committed):**
- `~/.config/niri/config.kdl` (after backup and `niri validate`)
- `~/.config/waybar/config.sway`, `~/.config/waybar/launch.sh`
- `~/.config/sway/workspace_overview.py`
- `~/.config/niri/config.kdl` → Mod+Grave bind (spawn the grid)

**Interfaces:**
- Consumes: everything above.
- Produces: the running sway session keeps working; niri's live config matches the reviewed repo config.

- [ ] **Step 1: Confirm before any destructive action**

Ask the user to confirm the live Scroll uninstall (`yay -R sway-scroll` and removing `~/.config/scroll`, `scroll.desktop`, `overview.sh`). Do not run it without a yes.

- [ ] **Step 2: Deploy the niri config (backup first, validate before copy)**

```bash
TS=$(date +%Y%m%d-%H%M%S)
cp -a /home/kk/.config/niri/config.kdl /home/kk/.config/niri/config.kdl.bak.$TS
niri validate -c /home/kk/dotfiles-repo/config/niri/config.kdl; echo "validate exit $?"
```

Only if validate exits 0:

```bash
cp /home/kk/dotfiles-repo/config/niri/config.kdl /home/kk/.config/niri/config.kdl
cmp /home/kk/dotfiles-repo/config/niri/config.kdl /home/kk/.config/niri/config.kdl && echo "niri live == repo"
```

Rollback (if needed at login): `cp /home/kk/.config/niri/config.kdl.bak.$TS /home/kk/.config/niri/config.kdl`.

- [ ] **Step 3: Deploy the bar and overview under the running sway session**

```bash
cp /home/kk/dotfiles-repo/config/waybar/config.sway /home/kk/.config/waybar/config.sway
cp /home/kk/dotfiles-repo/config/waybar/launch.sh /home/kk/.config/waybar/launch.sh
cp /home/kk/dotfiles-repo/config/sway/workspace_overview.py /home/kk/.config/sway/workspace_overview.py
chmod +x /home/kk/.config/sway/workspace_overview.py /home/kk/.config/waybar/launch.sh
/home/kk/.config/waybar/launch.sh >/dev/null 2>&1 &
sleep 3; pgrep -cx waybar
```

Expected: exactly `1`.

- [ ] **Step 4: Sway smoke test (must still work)**

```bash
swaymsg -t get_version >/dev/null && echo "sway responsive"
sway -c /home/kk/.config/sway/config -C >/dev/null 2>&1; echo "sway -C: $?"
```

Expected: both OK. Then open the grid and close it through its own toggle (Mod+Grave), checking the PID file appears and clears.

- [ ] **Step 5: Record the first-login checklist (niri cannot be verified headless)**

Write the checklist into the final report for the user's next niri login: the niri bar shows the capsule and the app name; the Arch launcher opens the grid; Mod+Grave opens the grid (not niri's overview); the grid lists niri workspaces with apps; dock (cairo-dock) still reserves its space with stock decorations (struts removed); window borders are the plain 2px; no corner rounding. If the dock is mispositioned, the rollback is the `.bak` file.

- [ ] **Step 6: Final repo checks and push**

```bash
cd /home/kk/dotfiles-repo
python3 -m unittest config/sway/tests/test_overview_backend.py 2>&1 | tail -1
python3 /tmp/shared-bar-check.py && /tmp/niri-stock-check.sh && niri validate -c config/niri/config.kdl
sway -c config/sway/config -C >/dev/null 2>&1 && echo "sway -C OK"
git status --porcelain | wc -l
git push origin sway-ryzen
```

Expected: unit tests OK; both checks OK; niri valid; sway valid; clean tree; push succeeds.

---

## Self-review

- **Spec coverage:** Section 1 (remove scroll) → Task 2. Section 2 (niri config) → Tasks 1 and 3. Section 3 (overview backend) → Task 4 (and the Mod+Grave change in Task 6). Section 4 (shared bar) → Task 5. Section 5 (live deploy/verification) → Task 6. Backup requirement → Task 1 and Task 6 Step 2.
- **Placeholder scan:** no TBD/TODO; every step gives the command or the exact text.
- **Type consistency:** `choose_backend`, `SwayBackend`, `NiriBackend` and their `workspaces()/windows()/focus()` names are the same in the tests (Task 4 Step 2) and the implementation (Task 4 Step 4).

**Coverage fix (applied):** the spec requires Mod+Grave under niri to open the Python grid instead of `toggle-overview`. Task 3 Step 2b below adds it to the repo config so it is committed with the decoration change.

**Task 3, Step 2b — Mod+Grave opens the Python grid under niri:**

In `config/niri/config.kdl`, in the `binds { ... }` block, replace:

```
    Mod+Grave repeat=false { toggle-overview; }
```

with:

```
    Mod+Grave repeat=false { spawn "python3" "/home/kk/.config/sway/workspace_overview.py"; }
```

The comment directly above it (`// Overview: bound to Mod+Grave ...`) is updated to: `// Overview: Mod+Grave (Super tap via keyd) opens the shared workspace grid. niri's native overview stays on: niri msg action toggle-overview.`

Validate with `niri validate -c config/niri/config.kdl` (exit 0) before the Task 3 commit.
