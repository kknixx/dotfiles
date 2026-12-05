#!/usr/bin/env python3
# SoundBar "Pulse" mode, ported from the soundbar@karthickk.gitlab.com GNOME
# extension to a waybar custom module. Continuous stream (no "interval" in the
# module config): one glyph line per cava frame; an empty line hides the whole
# module via the fork's "hide-empty-text" (custom.cpp: event_box_.hide()).
#
# Fidelity — ported 1:1 from the extension:
#   cava-controller.js  cava raw 16-bit LE mono frames; per-frame max-
#     normalisation + sqrt scaling into [min-h, max-h]; rise/fall smoothing
#     (alpha per direction) committed only when |delta| > 0.3; silence snap to
#     min-h after --zero-frames silent frames; min-active floor for fresh bins.
#   renderer.js _drawPulse()  FFT bins aggregated to --bars display bars:
#     bar = round(mean(heights[start:end])), end = max(start+1, floor((i+1)*bins/n)).
#   renderer.js updateVisibility()  muted or silent -> hidden.
#
# Deviations forced by text rendering (accepted in design review):
#   no glow halo, heights quantised to 8 block-glyph levels, bar width is the
#   font metric. Colours live in style.css (#custom-soundbar / its label), not here.
#
# The extension hides only after 10 silent frames and shows a flat ~0.5s settle
# (all bars at min height) in between — in glyph form that settle IS a "▁▁▁"
# underscore line, which the brief explicitly rules out. So the default here is
# --hide-silence 1: the module vanishes on the first silent frame, no trace.
# --hide-silence 10 restores the extension's exact timing if ever wanted.
#
# Flag defaults = the saved dconf values of
# org.gnome.shell.extensions.audio-visual (pulse-bar-count 11, bar-count 32,
# framerate 20, sensitivity 120, noise-floor 120, silence-zero-frames 3,
# alpha-rise 0.55, alpha-fall 1.0, max-height 32, hide-when-silent true).

import argparse
import glob
import math
import os
import select
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time

GLYPHS = "\u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588"  # U+2581..U+2588, in CaskaydiaMono NF
COMMIT_THRESHOLD = 0.3   # cava-controller.js: commit only |h - prev| > 0.3
LEVEL_PX = 4             # max-h 32 / 8 glyph levels: one level per 4px band
TMP_PREFIX = "soundbar-cava-config-"

_stop = False


def _handle_signal(*_):
    global _stop
    _stop = True


def parse_args():
    p = argparse.ArgumentParser(description="SoundBar Pulse visualiser for waybar")
    p.add_argument("--bars", type=int, default=11, help="display bars (pulse-bar-count)")
    p.add_argument("--bins", type=int, default=32, help="cava FFT bins (bar-count)")
    p.add_argument("--fps", type=int, default=20, help="cava framerate")
    p.add_argument("--sens", type=int, default=120, help="cava sensitivity")
    p.add_argument("--noise", type=int, default=120, help="silence noise floor (raw units)")
    p.add_argument("--zero-frames", type=int, default=3, help="silent frames before snap-to-min")
    p.add_argument("--rise", type=float, default=0.55, help="smoothing alpha, rising (alpha-rise)")
    p.add_argument("--fall", type=float, default=1.0, help="smoothing alpha, falling (alpha-fall)")
    p.add_argument("--hide-silence", type=int, default=1,
                   help="silent frames before hiding (1 = no flat settle, 10 = extension-exact)")
    p.add_argument("--min-h", type=int, default=2, help="floor height px (MIN_HEIGHT)")
    p.add_argument("--max-h", type=int, default=32, help="full height px (max-height)")
    p.add_argument("--min-active", type=int, default=4, help="fresh-bin floor px (MIN_ACTIVE_HEIGHT)")
    p.add_argument("--gap", type=float, default=6.0,
                   help="inter-bar gap px, emitted as Pango letter_spacing markup "
                        "(extension draws bar:gap = 2:1; 0 = tiled glyphs)")
    return p.parse_args()


class Visualizer:
    """Port of CavaController's mono frame path + renderer.js _drawPulse()."""

    def __init__(self, a):
        self.a = a
        self.heights = [float(a.min_h)] * a.bins   # committed smoothed heights
        self.silent = 0                            # consecutive silent frames

    def frame(self, raw):
        """One raw 16-bit LE mono frame -> True if any height committed."""
        a = self.a
        n = a.bins
        vals = [abs(v) for v in struct.unpack("<%dh" % n, raw[: n * 2])]
        max_val = max([1] + vals)                  # JS seeds maxVal at 1
        self.silent = self.silent + 1 if max_val < a.noise else 0

        if self.silent >= a.zero_frames:
            # Snap all bars to the floor (extension: silence-zero-frames).
            changed = False
            for i in range(n):
                if self.heights[i] != a.min_h:
                    self.heights[i] = float(a.min_h)
                    changed = True
            return changed

        changed = False
        inv = 1.0 / max_val
        for i in range(n):
            v = vals[i]
            norm = v * inv
            target = max(a.min_h, math.sqrt(norm) * a.max_h)
            if self.silent == 0 and v > 0 and target < a.min_active:
                target = a.min_active
            prev = self.heights[i]
            alpha = a.fall if target < prev else a.rise
            h = prev * (1 - alpha) + target * alpha
            if abs(h - prev) > COMMIT_THRESHOLD:
                self.heights[i] = h
                changed = True
        return changed

    def glyph_line(self):
        """Aggregate bins -> display bars -> 8-level block glyphs (one line)."""
        a = self.a
        n, k = a.bins, a.bars
        out = []
        for i in range(k):
            start = (i * n) // k
            end = max(start + 1, ((i + 1) * n) // k)
            seg = self.heights[start:end]
            # JS Math.round is half-up; Python round() is half-even — match JS.
            bar_h = math.floor(sum(seg) / len(seg) + 0.5)
            level = math.floor(bar_h / LEVEL_PX + 0.5) - 1
            out.append(GLYPHS[min(7, max(0, level))])
        line = "".join(out)
        if a.gap > 0:
            # waybar labels parse Pango markup (ALabel::setLabelMarkup -> set_markup).
            # letter_spacing is in 1/1024 px units (measured: 1024 == one 1px gap).
            line = '<span letter_spacing="%d">%s</span>' % (round(a.gap * 1024), line)
        return line


def write_cava_config(a):
    """The extension's exact generated config (channels=mono; vu-meter/stereo not ported)."""
    cfg = (
        "[general]\n"
        "bars = %d\n"
        "framerate = %d\n"
        "sensitivity = %d\n"
        "\n[input]\n"
        "method = pulse\n"
        "source = auto\n"
        "\n[output]\n"
        "method = raw\n"
        "bit_format = 16bit\n"
        "channels = mono\n"
        "raw_target = /dev/stdout\n"
    ) % (a.bins, a.fps, a.sens)
    fd, path = tempfile.mkstemp(prefix=TMP_PREFIX)
    with os.fdopen(fd, "w") as f:
        f.write(cfg)
    return path


def cleanup_old_tmp_configs():
    """Extension's _cleanupOldTempFiles(): drop configs left by killed runs."""
    for p in glob.glob(os.path.join(tempfile.gettempdir(), TMP_PREFIX + "*")):
        try:
            os.unlink(p)
        except OSError:
            pass


def sink_watch(state):
    """Daemon thread: track default-sink mute + sink changes.

    Event-driven via `pactl subscribe` (one long-lived fork, zero churn —
    the extension got these as Gvc signals). If subscribe ever dies, fall back
    to 1s polling so mute/sink tracking degrades instead of disappearing.
    """
    def query():
        try:
            name = subprocess.run(["pactl", "get-default-sink"], capture_output=True,
                                  text=True, timeout=2).stdout.strip()
            if not name:
                return
            mute = subprocess.run(["pactl", "get-sink-mute", name], capture_output=True,
                                  text=True, timeout=2).stdout.strip()
        except Exception:
            return
        state["muted"] = "Mute: yes" in mute
        if state.get("sink") is not None and name != state["sink"]:
            state["restart"] = True   # main loop restarts cava on the new monitor
        state["sink"] = name

    query()
    while not _stop:
        try:
            sub = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, text=True)
        except Exception:
            sub = None
        if sub is None:
            time.sleep(1.0)
            query()
            continue
        died = False
        try:
            for line in sub.stdout or ():
                if _stop:
                    break
                if " on sink #" in line:   # not "sink-input #" — sinks only
                    query()
        except Exception:
            died = True
        finally:
            try:
                sub.terminate()
            except Exception:
                pass
        if _stop:
            break
        if died:
            time.sleep(1.0)
            query()


def main():
    a = parse_args()
    if a.bars < 1 or a.bins < 1:
        sys.exit("bars/bins must be >= 1")

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    cleanup_old_tmp_configs()
    cfg_path = write_cava_config(a)
    viz = Visualizer(a)
    state = {"sink": None, "muted": False, "restart": False}
    threading.Thread(target=sink_watch, args=(state,), daemon=True).start()

    frame_size = a.bins * 2
    buf = b""
    cava = None
    last_spawn = 0.0
    last_line = None
    last_visible = None

    def spawn():
        nonlocal cava, last_spawn
        cava = subprocess.Popen(["cava", "-p", cfg_path],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
        last_spawn = time.monotonic()

    def emit(line):
        try:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()
        except BrokenPipeError:
            # waybar went away (restart/kill): our stdout pipe is dead. cava's
            # own pipe to us would die with us via SIGPIPE — nothing to adopt.
            shutdown(1)

    def shutdown(code=0):
        global _stop
        _stop = True
        if cava is not None and cava.poll() is None:
            try:
                cava.terminate()          # extension stops cava with signal 15
                cava.wait(timeout=1)
            except Exception:
                try:
                    cava.kill()
                except Exception:
                    pass
        try:
            os.unlink(cfg_path)
        except OSError:
            pass
        os._exit(code)                   # skip interpreter shutdown flush noise

    try:
        while not _stop:
            if state["restart"]:
                state["restart"] = False
                if cava is not None and cava.poll() is None:
                    cava.terminate()
                    try:
                        cava.wait(timeout=1)
                    except Exception:
                        cava.kill()
                buf = b""
                spawn()

            if cava is None or cava.poll() is not None:
                # cava died (server restart, sink removed, ...): supervise it.
                # Back off briefly if it died right after spawning (no sink).
                if time.monotonic() - last_spawn < 0.5:
                    time.sleep(0.5)
                buf = b""
                spawn()
                continue

            r, _, _ = select.select([cava.stdout], [], [], 0.05)
            if not r:
                continue
            chunk = os.read(cava.stdout.fileno(), 4096)
            if not chunk:                # EOF: cava exited; respawn next loop
                cava = None
                continue
            buf += chunk
            while len(buf) >= frame_size:
                raw, buf = buf[:frame_size], buf[frame_size:]
                viz.frame(raw)
                visible = (not state["muted"]) and viz.silent < a.hide_silence
                if visible != last_visible:
                    last_visible = visible
                    line = viz.glyph_line() if visible else ""
                    last_line = line
                    emit(line)
                elif visible:
                    line = viz.glyph_line()
                    if line != last_line:
                        last_line = line
                        emit(line)
    except KeyboardInterrupt:
        shutdown(0)
    shutdown(0)   # SIGTERM/_stop path: terminate cava + remove temp config


if __name__ == "__main__":
    main()