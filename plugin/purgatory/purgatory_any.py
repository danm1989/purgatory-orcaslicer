# /// script
# requires-python = ">=3.12"
# dependencies = []
#
# [tool.orcaslicer.plugin]
# name = "Purgatory"
# description = "Where your print waits for judgement. Shows where your multicolour purge goes after every slice, and how to optimise it: colour transitions, leaner flush values for every filament pair, plate splits and nozzle/hotend grouping. Optional read-only link to your printer to check what is loaded in the AMS/MMU."
# author = "Dan J Moore"
# version = "0.1.0"
# ///

# Purgatory - where your print waits for judgement.
# Multicolour purge analysis for OrcaSlicer.
# Copyright (c) 2026 Dan J Moore. All rights reserved except as granted below.
#
# SPDX-License-Identifier: LicenseRef-PolyForm-Shield-1.0.0
# Licensed under the PolyForm Shield License 1.0.0:
#   https://polyformproject.org/licenses/shield/1.0.0
# The full terms are in the LICENSE file that comes with this plugin. Anyone you pass
# this file to must also get those terms (or the link above) and the notice below.
#
# Required Notice: Copyright (c) 2026 Dan J Moore

"""Purgatory: shows where your multicolour purge goes after each slice and how to optimise it.

Reads the G-code only, never edits it. The printer link is opt-in and read-only."""

import copy
import json
import logging
import math
import os
import re
import socket
import ssl
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from itertools import product
from pathlib import Path

import orca

try:  # Pages lives in a submodule on some builds.
    import orca.pages  # noqa: F401
except ImportError:  # pragma: no cover - depends on the host build
    pass

PLUGIN_NAME = "Purgatory"
PLUGIN_VERSION = "0.1.0"
BUILD_TARGET = "any"

log = logging.getLogger("purgatory")
if not log.handlers:
    _h = logging.StreamHandler(sys.stderr)  # Orca tees stderr into its python_*.log
    _h.setFormatter(logging.Formatter("[Purgatory] %(levelname)s %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
log.info("%s %s (%s build) imported", PLUGIN_NAME, PLUGIN_VERSION, BUILD_TARGET)

# Branding: logo shown in the tab header, and the white line-art icon on the tab itself

LOGO_DATA_URI = (
    "data:image/svg+xml;base64,"
    "PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNTYg"
    "MjU2Ij48ZGVmcz48bGluZWFyR3JhZGllbnQgaWQ9ImciIHgxPSIwIiB5MT0iMCIgeDI9IjEiIHky"
    "PSIxIj48c3RvcCBvZmZzZXQ9IjAiIHN0b3AtY29sb3I9IiNGRkZGRkYiLz48c3RvcCBvZmZzZXQ9"
    "IjEiIHN0b3AtY29sb3I9IiNDOUQ2RTgiLz48L2xpbmVhckdyYWRpZW50PjxsaW5lYXJHcmFkaWVu"
    "dCBpZD0iYmwiIHgxPSIwIiB5MT0iMCIgeDI9IjEiIHkyPSIwIj48c3RvcCBvZmZzZXQ9IjAiIHN0"
    "b3AtY29sb3I9IiM4RkQzRkYiLz48c3RvcCBvZmZzZXQ9IjEiIHN0b3AtY29sb3I9IiNCNDlDRkYi"
    "Lz48L2xpbmVhckdyYWRpZW50PjwvZGVmcz48ZyB0cmFuc2Zvcm09InRyYW5zbGF0ZSgxMjggMTUw"
    "KSBzY2FsZSgxLjIyKSB0cmFuc2xhdGUoLTEyOCAtMTU2KSI+PHBhdGggZD0iTTUyIDIxNCBIMjA0"
    "IEMyMTggMjE0IDIyMiAxOTYgMjA2IDE5MCBDMjIyIDE4NCAyMTggMTYwIDE5NiAxNjAgSDE4NCBD"
    "MjAwIDE1NCAxOTggMTI4IDE3NiAxMjggSDE2NCBDMTc2IDEyMCAxNzIgOTggMTUwIDk4IEgxMTIg"
    "QzkwIDk4IDg0IDEyMCA5NiAxMjggSDg0IEM2MiAxMjggNTggMTU0IDc0IDE2MCBINjIgQzM4IDE2"
    "MCAzNiAxODQgNTIgMTkwIEMzNiAxOTYgNDAgMjE0IDUyIDIxNCBaIiBmaWxsPSJ1cmwoI2JsKSIv"
    "PjxwYXRoIGQ9Ik03MCAxNzYgQzExMCAxNjggMTUwIDE2OCAxOTAgMTc2IE05MCAxNDQgQzExNiAx"
    "MzggMTQyIDEzOCAxNjggMTQ0IE0xMTAgMTE0IEMxMjIgMTExIDEzNCAxMTEgMTQ2IDExNCIgZmls"
    "bD0ibm9uZSIgc3Ryb2tlPSIjMDAwIiBzdHJva2Utb3BhY2l0eT0iLjE4IiBzdHJva2Utd2lkdGg9"
    "IjYiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIvPjwvZz48ZWxsaXBzZSBjeD0iMTMwIiBjeT0iNDAi"
    "IHJ4PSI1MCIgcnk9IjE1IiBmaWxsPSJub25lIiBzdHJva2U9InVybCgjZykiIHN0cm9rZS13aWR0"
    "aD0iMTIiLz48L3N2Zz4="
)

# get_icon() must return the path of an image file; SVG markup or a data: URI shows no icon.
TAB_ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"><ellipse cx="12" cy="3.6" rx="4.6" ry="1.5"/><path d="M4 21H20C21.6 21 21.6 18.6 20 18.4C21.4 17.8 21 15.6 19 15.6H17.6C19 15 18.6 12.6 16.6 12.6H15.2C16.2 12 15.6 9.6 13.6 9.6H10.4C8.4 9.6 7.8 12 8.8 12.6H7.4C5.4 12.6 5 15 6.4 15.6H5C3 15.6 2.6 17.8 4 18.4C2.4 18.6 2.4 21 4 21Z"/></svg>'
)


def _data_dir():
    """A folder inside OrcaSlicer's data folder for the tab icon (not the plugin folder)."""
    here = Path(__file__).resolve().parent
    for parent in here.parents:
        if parent.name == "OrcaSlicer":
            return parent / "purgatory"
    if sys.platform.startswith("win"):
        root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return root / "OrcaSlicer" / "purgatory"


TAB_ICON_FILE = _data_dir() / "purgatory_tab.svg"


def icon_path():
    try:
        if not TAB_ICON_FILE.exists() or TAB_ICON_FILE.read_text(encoding="utf-8") != TAB_ICON_SVG:
            TAB_ICON_FILE.parent.mkdir(parents=True, exist_ok=True)
            TAB_ICON_FILE.write_text(TAB_ICON_SVG, encoding="utf-8")
    except OSError:
        log.exception("Could not write the tab icon to %s", TAB_ICON_FILE)
        return ""
    return str(TAB_ICON_FILE)


# Appearance: Default is Purgatory's own palette, following Orca's light/dark mode

BRAND_ACCENT = "#7E86F0"
LOOK_FILE = _data_dir() / "appearance.json"
LOOK_THEMES = ("default", "orca", "custom")
LOOK_FONTS = ("def", "sans", "wide", "serif", "mono")
LOOK_SIZES = (90, 100, 110, 120)
LOOK_KEYS = ("accent", "bg", "card", "border", "fg", "muted")
LOOK_DEFAULTS = {"theme": "default", "font": "def", "size": 100,
                 "custom": {"accent": BRAND_ACCENT, "bg": "#2b2b2e", "card": "#333336", "border": "#45454a",
                            "fg": "#e8e8e8", "muted": "#9a9a9e"}}


def parse_look(value):
    """Validated appearance settings; anything unknown falls back to Default."""
    v = value if isinstance(value, dict) else {}
    th = "orca" if v.get("theme") in ("light", "dark") else v.get("theme")  # old Orca light and dark themes
    out = {"theme": th if th in LOOK_THEMES else "default",
           "font": v.get("font") if v.get("font") in LOOK_FONTS else "def",
           "size": v.get("size") if v.get("size") in LOOK_SIZES else 100}
    c = v.get("custom") if isinstance(v.get("custom"), dict) else {}
    out["custom"] = {k: (str(c[k]).lower() if re.fullmatch(r"#[0-9A-Fa-f]{6}", str(c.get(k))) else d)
                     for k, d in LOOK_DEFAULTS["custom"].items()}
    return out


def load_look():
    try:
        return parse_look(json.loads(LOOK_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return parse_look({})


def save_look(value):
    look = parse_look(value)
    try:
        LOOK_FILE.parent.mkdir(parents=True, exist_ok=True)
        LOOK_FILE.write_text(json.dumps(look, indent=2), encoding="utf-8")
    except OSError:
        log.exception("Could not save appearance to %s", LOOK_FILE)
    return look


DEFAULTS = {
    # Pop a notification in the 3D view after each multicolour slice.
    "notify": True,
    # Hotends available per extruder, e.g. "1,6" for an H2C with a six-hotend rack fitted on
    # extruder 2. Empty = read extruder_max_nozzle_count from the printer profile.
    "hotends_per_extruder": "",
    # Skip files bigger than this (MB) so a giant print can't stall the analysis thread.
    "max_file_mb": 600,
    # Contingency added on top of the modelled flush for each pair before suggesting it (%).
    # Also settable in the tab; the tab's value wins.
    "flush_margin_pct": 15,
}

FLUSH_FILE = _data_dir() / "flush.json"
MARGIN_RANGE = (0, 100)


def margin_load():
    try:
        v = json.loads(FLUSH_FILE.read_text(encoding="utf-8")).get("margin_pct")
        return max(MARGIN_RANGE[0], min(MARGIN_RANGE[1], int(v)))
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _pct(value):
    try:
        return max(MARGIN_RANGE[0], min(MARGIN_RANGE[1], int(round(float(value)))))
    except (TypeError, ValueError, OverflowError):
        return None


def contLoad():
    """Contingency: global default, per colour step and per pair; the most specific wins."""
    try:
        d = json.loads(FLUSH_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    out = {"by_step": {}, "by_pair": {}}
    for k in ("by_step", "by_pair"):
        for key, v in (d.get(k) or {}).items() if isinstance(d.get(k), dict) else []:
            v = _pct(v)
            if v is not None:
                out[k][str(key)[:40]] = v
    return out


def contSave(patch):
    """Merge one change from the page (a value of None or "" removes an override)."""
    try:
        d = json.loads(FLUSH_FILE.read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    cur = contLoad()
    patch = patch if isinstance(patch, dict) else {}
    if "global" in patch and _pct(patch["global"]) is not None:
        d["margin_pct"] = _pct(patch["global"])
    for k in ("by_step", "by_pair"):
        for key, v in (patch.get(k) or {}).items() if isinstance(patch.get(k), dict) else []:
            if v in (None, "") or _pct(v) is None:
                cur[k].pop(str(key), None)
            else:
                cur[k][str(key)[:40]] = _pct(v)
        d[k] = cur[k]
    try:
        FLUSH_FILE.parent.mkdir(parents=True, exist_ok=True)
        FLUSH_FILE.write_text(json.dumps(d, indent=1), encoding="utf-8")
    except OSError:
        log.exception("Could not save the flush contingency to %s", FLUSH_FILE)


def margin_save(value):
    v = _pct(value)
    if v is not None:
        contSave({"global": v})
    return v

TOWER_FEATURES = {"prime tower", "wipe tower"}
EXCLUDED_MODEL_FEATURES = {"custom", ""}
MAX_EXHAUSTIVE = 1024  # filament->extruder groupings tried exhaustively before hill climbing

RE_E = re.compile(r"\bE(-?\d*\.?\d+)")
RE_T = re.compile(r"^T(\d+)(?:\s+H(\d+))?")
RE_M620 = re.compile(r"^M620 S(\d+)")
RE_M621 = re.compile(r"^M621 S(\d+)")
RE_M486 = re.compile(r"^M486 S(-?\d+)")
RE_NUM = re.compile(r"-?\d+(?:\.\d+)?")
RE_M73R = re.compile(r"\bR(\d+)")
RE_DUR = re.compile(r"(\d+(?:\.\d+)?)\s*([dhms])")

# Time model for filament changes (all estimates). Profile values win; these fill gaps.
DEFAULT_LOAD_S = 25.0      # machine_load_filament_time
DEFAULT_UNLOAD_S = 25.0    # machine_unload_filament_time
DEFAULT_SWITCH_S = 5.0     # machine_switch_extruder_time (two-nozzle printers)
DEFAULT_HOTEND_S = 20.0    # machine_hotend_change_time (hotend racks), when the profile has none
DEFAULT_FLUSH_SPEED = 10.0  # mm3/s while purging, when filament_flush_volumetric_speed is absent


def printerModel(cfg):
    m = str(cfg.get("printer_model", "") or "").strip().strip('"')
    return m or str(cfg.get("printer_settings_id", "") or "").strip().strip('"') or "Unknown printer"


def parseDur(text):
    """'1d 2h 3m 4s' -> seconds (None when nothing parses)."""
    tot = 0.0
    for v, u in RE_DUR.findall(str(text or "")):
        tot += float(v) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u]
    return int(tot) if tot > 0 else None


def changeTimes(cfg, plate, user=None):
    """Seconds per kind of change: yours or measured, else the profile, else a default."""
    src, prof, prof_src = {}, {}, {}
    user = user or {}

    def val(key, default, label):
        v = pick(floats(cfg.get(key)), 0, None)
        if v is not None and v > 0:
            prof[label], prof_src[label] = float(v), "profile"
        else:
            prof[label], prof_src[label] = default, "assumed"
        if label in user:
            src[label] = user[label][1]
            return float(user[label][0])
        src[label] = prof_src[label]
        return prof[label]
    t = {
        "load": val("machine_load_filament_time", DEFAULT_LOAD_S, "load"),
        "unload": val("machine_unload_filament_time", DEFAULT_UNLOAD_S, "unload"),
        "switch": val("machine_switch_extruder_time", DEFAULT_SWITCH_S, "switch") if plate.extruders > 1 else 0.0,
        "hotend": val("machine_hotend_change_time", DEFAULT_HOTEND_S, "hotend") if max(plate.caps) > 1 else 0.0,
    }
    speeds = [v for v in floats(cfg.get("filament_flush_volumetric_speed")) if v and v > 0]
    if speeds:
        prof["flush_speed"], prof_src["flush_speed"] = sum(speeds) / len(speeds), "profile"
    else:
        prof["flush_speed"], prof_src["flush_speed"] = DEFAULT_FLUSH_SPEED, "assumed"
    if "flush_speed" in user:
        t["flush_speed"], src["flush_speed"] = float(user["flush_speed"][0]), user["flush_speed"][1]
    else:
        t["flush_speed"], src["flush_speed"] = prof["flush_speed"], prof_src["flush_speed"]
    t["swap"] = t["load"] + t["unload"]
    t["src"] = src
    t["profile"], t["profile_src"] = prof, prof_src
    return t


# Small helpers

def _bg(fn, *args):
    def run():
        try:
            fn(*args)
        except Exception:
            log.exception("Background task %s failed", getattr(fn, "__name__", "?"))
    threading.Thread(target=run, daemon=True).start()


def split_list(value):
    """Split an Orca list value: ``"a";"b"``, ``a;b`` or ``1,2,3``."""
    text = "" if value is None else str(value).strip()
    if not text:
        return []
    if '"' in text:
        return [q if q or not p else p.strip()
                for q, p in re.findall(r'"([^"]*)"|([^;,]+)', text)]
    sep = ";" if ";" in text else ","
    return [part.strip() for part in text.split(sep)]


def floats(value, default=None):
    out = []
    for item in split_list(value):
        try:
            out.append(float(item))
        except ValueError:
            out.append(default)
    return out


def ints(value):
    out = []
    for item in split_list(value):
        try:
            out.append(int(float(item)))
        except ValueError:
            out.append(None)
    return out


def pick(seq, i, default):
    if 0 <= i < len(seq) and seq[i] is not None and seq[i] != "":
        return seq[i]
    return default


def norm_colour(c):
    c = (c or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", c):
        return c[:7].upper()
    return "#888888"


def colour_word(hex_colour):
    """A rough colour name, only used to make advice text readable."""
    h = norm_colour(hex_colour)
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    mx, mn = max(r, g, b), min(r, g, b)
    if mx < 50:
        return "black"
    if mn > 215:
        return "white"
    if mx - mn < 25:
        return "grey"
    if r >= g and r >= b:
        if g > 0.8 * r and b < 0.5 * r:
            return "yellow"
        return "orange" if g > 0.55 * r and b < 0.5 * r else ("pink" if b > 0.6 * r else "red")
    if g >= r and g >= b:
        return "yellow" if r > 0.75 * g else "green"
    return "purple" if r > 0.6 * b else "blue"


def rgb01(hex_colour):
    h = norm_colour(hex_colour)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def orca_luma(hex_colour):
    """Luminance with the weights Orca's flush calculator uses."""
    r, g, b = rgb01(hex_colour)
    return r * 0.3 + g * 0.59 + b * 0.11


def _hsv(r, g, b):
    cmax, cmin = max(r, g, b), min(r, g, b)
    d = cmax - cmin
    if abs(d) < 0.001:
        h = 0.0
    elif cmax == r:
        h = 60.0 * math.fmod((g - b) / d, 6.0)
    elif cmax == g:
        h = 60.0 * ((b - r) / d + 2)
    else:
        h = 60.0 * ((r - g) / d + 4)
    s = 0.0 if abs(cmax) < 0.001 else d / cmax
    return h, s, cmax


TRANSLUCENT_RE = re.compile(r"translucent|transparent|\bclear\b|crystal|\bglow\b|\bnatural\b", re.I)


def colour_alpha(c):
    """Alpha (0-1) from an Orca colour like #RRGGBBAA; 1 when there is none."""
    c = (c or "").strip()
    return int(c[7:9], 16) / 255 if re.fullmatch(r"#[0-9a-fA-F]{8}", c) else 1.0


def vFlushRgb(src, dst, min_flush=0.0):
    """Flush (mm3) for src -> dst from colour alone."""
    fr, fg, fb = rgb01(src)
    tr, tg, tb = rgb01(dst)
    h1, s1, v1 = _hsv(fr, fg, fb)
    h2, s2, v2 = _hsv(tr, tg, tb)
    r1, r2 = math.radians(h1), math.radians(h2)
    dx = math.cos(r1) * s1 * v1 - math.cos(r2) * s2 * v2
    dy = math.sin(r1) * s1 * v1 - math.sin(r2) * s2 * v2
    hs = min(1.2, math.hypot(dx, dy))
    l1, l2 = fr * 0.3 + fg * 0.59 + fb * 0.11, tr * 0.3 + tg * 0.59 + tb * 0.11
    if l2 >= l1:
        lumi = (l2 - l1) ** 0.7 * 560.0
    else:
        lumi = (l1 - l2) * 80.0
        hs = min(0.67 * v2 + 0.33 * v1, hs)
    a, b = 230.0 * hs, lumi
    vol = math.sqrt(max(0.0, a * a + b * b - 2 * a * b * math.cos(math.radians(120.0))))
    return max(vol, 60.0) + max(0.0, min_flush)


# G-code scan (one streaming pass, read only)

def scan_gcode(path):
    """Stream an Orca G-code file and collect the raw numbers the analysis needs."""
    s = {
        "cfg": {}, "footer": {}, "layers_z": [], "initial": None, "is_bbl": False,
        "model_e": {}, "tower_e": {}, "other_e": {}, "tower_by_layer": {},
        "changes": [], "layer_obj_fils": {}, "objects_seen": [], "lines": 0,
    }
    model_e, tower_e, other_e = s["model_e"], s["tower_e"], s["other_e"]
    tower_by_layer, layer_obj_fils, changes = s["tower_by_layer"], s["layer_obj_fils"], s["changes"]
    cfg = s["cfg"]

    layer = -1
    feature = ""
    tower_marker = False
    in_change = False
    in_flush = False
    in_cfg = False
    obj = None
    have_named = False
    tool = None
    absolute_e = True
    last_e = 0.0
    pending = []  # changes waiting for the first model extrusion to learn their object
    seen_objects = set()

    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s["lines"] += 1
            if not line:
                continue
            c = line[0]
            if c == "G":
                c1 = line[1:2]
                if c1 in ("0", "1", "2", "3") and line[2:3] == " ":
                    if "E" not in line:
                        continue
                    code = line.split(";", 1)[0]
                    m = RE_E.search(code)
                    if not m:
                        continue
                    v = float(m.group(1))
                    if absolute_e:
                        de = v - last_e
                        last_e = v
                    else:
                        de = v
                    if tool is None or de == 0.0:
                        continue
                    if in_change or in_flush:
                        continue  # firmware/macro flush: sized from the matrix instead
                    if tower_marker or feature in TOWER_FEATURES:
                        tower_e[tool] = tower_e.get(tool, 0.0) + de
                        tl = tower_by_layer.setdefault(layer, {})
                        tl[tool] = tl.get(tool, 0.0) + de
                    elif layer < 0 or feature in EXCLUDED_MODEL_FEATURES:
                        other_e[tool] = other_e.get(tool, 0.0) + de
                    else:
                        model_e[tool] = model_e.get(tool, 0.0) + de
                        if de > 0:
                            key = obj or "Plate"
                            layer_obj_fils.setdefault(layer, {}).setdefault(key, set()).add(tool)
                            if pending:
                                for ch in pending:
                                    ch["obj"] = key
                                pending.clear()
                elif line.startswith("G92"):
                    m = RE_E.search(line.split(";", 1)[0])
                    if m:
                        last_e = float(m.group(1))
                continue
            if c == ";":
                if in_cfg:
                    if line.startswith("; CONFIG_BLOCK_END"):
                        in_cfg = False
                        continue
                    if " = " in line:
                        k, v = line[1:].split(" = ", 1)
                        cfg[k.strip()] = v.rstrip("\n")
                    continue
                t = line[1:].strip()
                if t.startswith("TYPE:"):
                    feature = t[5:].strip().lower()
                elif t.startswith("FEATURE:"):
                    feature = t[8:].strip().lower()
                elif t == "LAYER_CHANGE" or t == "CHANGE_LAYER":
                    layer += 1
                    s["layers_z"].append(None)
                elif t.startswith("Z:") or t.startswith("Z_HEIGHT:"):
                    try:
                        z = float(t.split(":", 1)[1])
                    except ValueError:
                        z = None
                    if s["layers_z"] and s["layers_z"][-1] is None:
                        s["layers_z"][-1] = z
                elif t.startswith("WIPE_TOWER_START"):
                    tower_marker = True
                elif t.startswith("WIPE_TOWER_END"):
                    tower_marker = False
                elif t.startswith("FLUSH_START"):
                    in_flush = True
                elif t.startswith("FLUSH_END"):
                    in_flush = False
                elif t.startswith("printing object "):
                    name = t[len("printing object "):]
                    copy = None
                    m = re.search(r"\s+id:\d+\s+copy\s+(\d+)\s*$", name)
                    if m:
                        copy = int(m.group(1))
                        name = name[:m.start()]
                    obj = name.strip() + (f" (copy {copy + 1})" if copy else "")
                    have_named = True
                elif t.startswith("stop printing object"):
                    obj = None
                elif t.startswith("start printing object, unique label id:"):
                    if not have_named:
                        obj = "Object " + t.rsplit(":", 1)[1].strip()
                elif t.startswith("CONFIG_BLOCK_START"):
                    in_cfg = True
                elif t.startswith("filament used [g] =") or t.startswith("total filament change ="):
                    s["footer"][t.split("=", 1)[0].strip()] = t.split("=", 1)[1].strip()
                elif "estimated printing time" in t and "=" in t:
                    sec = parseDur(t.split("=", 1)[1])
                    if sec and ("normal" in t or "print_s" not in s):
                        s["print_s"], s["print_src"] = sec, "footer"
                elif "total estimated time:" in t and "print_s" not in s:
                    sec = parseDur(t.split("total estimated time:", 1)[1].split(";", 1)[0])
                    if sec:
                        s["print_s"], s["print_src"] = sec, "header"
                if obj and obj not in seen_objects:
                    seen_objects.add(obj)
                    s["objects_seen"].append(obj)
                continue
            if c == "T":
                m = RE_T.match(line)
                if not m:
                    continue
                t_new = int(m.group(1))
                if t_new >= 255:
                    continue  # T255 / T1000 style unload or special commands
                hotend = int(m.group(2)) if m.group(2) is not None else None
                if tool is None:
                    tool = t_new
                    s["initial"] = t_new
                    s["initial_hotend"] = hotend
                elif t_new != tool:
                    ch = {"layer": layer, "frm": tool, "to": t_new, "hotend": hotend, "obj": None}
                    changes.append(ch)
                    pending.append(ch)
                    tool = t_new
                continue
            if c == "M":
                if line.startswith("M73 ") and "m73_s" not in s:
                    m = RE_M73R.search(line)
                    if m:
                        s["m73_s"] = int(m.group(1)) * 60
                if line.startswith("M83") and not line[3:4].isdigit():
                    absolute_e = False
                elif line.startswith("M82") and not line[3:4].isdigit():
                    absolute_e = True
                elif RE_M620.match(line):
                    in_change = True
                    s["is_bbl"] = True
                elif RE_M621.match(line):
                    in_change = False
                else:
                    m = RE_M486.match(line)
                    if m and not have_named:
                        n = int(m.group(1))
                        obj = None if n < 0 else f"Object {n}"
                continue
            if c == "E":
                if line.startswith("EXCLUDE_OBJECT_START") and not have_named:
                    m = re.search(r"NAME=(\S+)", line)
                    obj = m.group(1) if m else None
                elif line.startswith("EXCLUDE_OBJECT_END"):
                    obj = None
    # Changes after the last model extrusion (end G-code) keep obj=None.
    if not s["is_bbl"]:
        s["is_bbl"] = str(cfg.get("printer_model", "")).startswith("Bambu Lab")
    return s


# Analysis

class Plate:
    """Filament, extruder and flush data from the slice's config block."""

    def __init__(self, cfg, used, hotend_override=""):
        self.cfg = cfg
        colours = split_list(cfg.get("filament_colour"))
        self.n = max([len(colours)] + [f + 1 for f in used] + [1])
        self.colours = [norm_colour(pick(colours, i, "")) for i in range(self.n)]

        self.alpha = [colour_alpha(pick(colours, i, "")) for i in range(self.n)]
        support = ints(cfg.get("filament_is_support"))
        self.support = [(pick(support, i, 0) or 0) == 1 for i in range(self.n)]
        names = split_list(cfg.get("filament_settings_id"))
        types = split_list(cfg.get("filament_type"))
        self.names = [pick(names, i, f"Filament {i + 1}") for i in range(self.n)]
        self.types = [pick(types, i, "") for i in range(self.n)]
        self.translucent = [self.alpha[i] < 0.9 or bool(TRANSLUCENT_RE.search(f"{self.names[i]} {self.types[i]}"))
                            for i in range(self.n)]
        dens = floats(cfg.get("filament_density"))
        dias = floats(cfg.get("filament_diameter"))
        self.density = [pick(dens, i, 1.24) or 1.24 for i in range(self.n)]
        self.diameter = [pick(dias, i, 1.75) or 1.75 for i in range(self.n)]
        costs = floats(cfg.get("filament_cost"))
        self.cost_kg = [pick(costs, i, None) for i in range(self.n)]
        vendors = split_list(cfg.get("filament_vendor"))
        self.vendors = [pick(vendors, i, "") for i in range(self.n)]
        self.extruders = max(1, len(split_list(cfg.get("nozzle_diameter"))))
        fmap = ints(cfg.get("filament_map"))
        if fmap:
            self.fmap = [min(max((pick(fmap, i, 1) or 1) - 1, 0), self.extruders - 1) for i in range(self.n)]
        else:
            # No map in the G-code (tool changers, IDEX, older profiles): filament i is tool i.
            self.fmap = [min(i, self.extruders - 1) for i in range(self.n)]
        self.map_mode = str(cfg.get("filament_map_mode", "") or "").strip()
        caps = ints(hotend_override) if str(hotend_override).strip() else ints(cfg.get("extruder_max_nozzle_count"))
        self.caps = [max(1, pick(caps, e, 1) or 1) for e in range(self.extruders)]
        self.caps_from_profile = not str(hotend_override).strip()
        # Flushing volumes: n*n per extruder (multi-extruder printers store one block each).
        vals = floats(cfg.get("flush_volumes_matrix"), 0.0)
        nf = len(colours) or self.n
        self.nf = nf
        self.blocks = []
        if nf and len(vals) >= nf * nf:
            for b in range(len(vals) // (nf * nf)):
                self.blocks.append(vals[b * nf * nf:(b + 1) * nf * nf])
        mult = floats(cfg.get("flush_multiplier"), 1.0)
        self.mult = [pick(mult, e, pick(mult, 0, 1.0)) for e in range(self.extruders)]
        # No matrix (older or non-Bambu style profiles): the profile's per-filament unload/load
        # vector, where a flush a -> b costs unload[a] + load[b].
        vec = floats(cfg.get("flush_volumes_vector"), 0.0)
        self.vector = vec if not self.blocks and len(vec) >= 2 * self.n else []
        self.flush_source = "matrix" if self.blocks else ("vector" if self.vector else "none")
        self.has_matrix = bool(self.blocks or self.vector)
        self.prime_mode = str(cfg.get("prime_volume_mode", "") or "")

    def cell(self, extruder, a, b):
        """The raw number in Flushing volumes for a -> b (before the multiplier)."""
        if a == b or a is None or b is None:
            return 0.0
        if self.blocks:
            if a >= self.nf or b >= self.nf:
                return 0.0
            block = self.blocks[extruder] if extruder < len(self.blocks) else self.blocks[0]
            return max(0.0, block[a * self.nf + b] or 0.0)
        if self.vector and 2 * b + 1 < len(self.vector):
            return max(0.0, (self.vector[2 * a] or 0.0) + (self.vector[2 * b + 1] or 0.0))
        return 0.0

    def flush_mm3(self, extruder, a, b):
        v = self.cell(extruder, a, b)
        return v * self.mult[extruder] if self.blocks else v

    def min_flush(self, extruder, a):
        """Nozzle volume Orca adds to every flush, less what a long retraction already pulled out."""
        cfg = self.cfg
        vol = pick(floats(cfg.get("nozzle_volume")), extruder, 0.0) or 0.0
        level = pick(ints(cfg.get("enable_long_retraction_when_cut")), 0, 0) or 0
        machine_on = (pick(ints(cfg.get("long_retractions_when_cut")), extruder, 0) or 0) == 1
        retract = (pick(floats(cfg.get("retraction_distances_when_cut")), extruder, 18.0) or 18.0) if level and machine_on else 0.0
        fil_on = pick(ints(cfg.get("filament_long_retractions_when_cut")), a, 0) or 0
        if fil_on == 0:
            retract = 0.0
        elif fil_on == 1 and level == 2:
            retract = pick(floats(cfg.get("filament_retraction_distances_when_cut")), a, retract) or retract
        return max(0.0, vol - math.pi * 1.75 * 1.75 / 4.0 * retract)

    def mm3_to_g(self, f, mm3):
        return mm3 * pick(self.density, f, 1.24) / 1000.0

    def e_to_g(self, f, e_mm):
        d = pick(self.diameter, f, 1.75)
        return self.mm3_to_g(f, e_mm * math.pi * d * d / 4.0)

    def ext_label(self, e):
        if self.extruders == 2 and str(self.cfg.get("printer_model", "")).startswith("Bambu Lab"):
            side = "Left" if e == 0 else "Right"
            rack = f", {self.caps[e]} hotends" if self.caps[e] > 1 else ""
            return f"{side} (extruder {e + 1}{rack})"
        rack = f" ({self.caps[e]} hotends)" if self.caps[e] > 1 else ""
        return f"Extruder {e + 1}{rack}"


MAX_CUT = 0.6          # never suggest cutting a flush by more than this in one step
INTO_TRANSLUCENT = 1.35  # a see-through filament shows any of the old colour left in it
FROM_TRANSLUCENT = 0.8   # a weakly pigmented filament is covered quickly
MATERIAL_CHANGE = 1.15   # different material types: the old one lingers in the melt zone longer
TO_SUPPORT = 230.0       # Orca's flush into a support filament (colour doesn't matter there)
FROM_SUPPORT = 700.0     # Orca's minimum flush out of a support filament


def vFlushModel(plate, e, a, b):
    """Modelled flush (mm3) for a -> b with no contingency, and the reasons that shaped it."""
    why = []
    nozzle = plate.min_flush(e, a)
    if plate.support[b]:
        return TO_SUPPORT + nozzle, ["Into Support"]
    ca = "#FFFFFF" if plate.alpha[a] == 0 else plate.colours[a]  # Orca reads fully clear as white
    cb = "#FFFFFF" if plate.alpha[b] == 0 else plate.colours[b]
    colour = vFlushRgb(ca, cb, 0.0)
    step = orca_luma(cb) - orca_luma(ca)
    why.append("Dark to Light" if step > 0.15 else "Light to Dark" if step < -0.15 else "Similar Brightness")
    if plate.translucent[b]:
        colour *= INTO_TRANSLUCENT
        why.append("Into Translucent")
    elif plate.translucent[a]:
        colour *= FROM_TRANSLUCENT
        why.append("From Translucent")
    ta, tb = _type_key(plate.types[a]), _type_key(plate.types[b])
    if ta and tb and ta != tb:
        colour *= MATERIAL_CHANGE
        why.append(f"{plate.types[a]} to {plate.types[b]}")
    vol = colour + nozzle
    if plate.support[a]:
        vol = max(vol, FROM_SUPPORT)
        why.append("Out of Support")
    return vol, why


def autoCont(why):
    """Purgatory's suggested contingency for a swap. Shown only; it's added just when the user types it in."""
    m = {"Dark to Light": 10, "Light to Dark": 2}.get(why[0], 5)
    if any(w in ("Into Translucent", "Out of Support") or " to " in w for w in why[1:]):
        m += 5
    return m


def flushDecide(now, model, margin_pct, strict=False, cap=True, step=5):
    """What to do with one flush value. step=1 for a value the user set, so it isn't rounded up to 5."""
    target = step * math.ceil(model * (1 + margin_pct / 100.0) / step - 1e-9)
    if now - target >= max(20.0, 0.1 * now):
        if not cap:  # a proven value: the user printed it clean, so the whole cut is allowed
            return "lower", target, False
        return "lower", step * math.ceil(max(target, now * (1 - MAX_CUT)) / step - 1e-9), target < now * (1 - MAX_CUT)
    if (target - now >= max(20.0, 0.1 * target)) if strict else bleed_risk(now, model):
        return "raise", target, False
    return "ok", now, False


def bleed_risk(now, model):
    """The slice's value is clearly under the model, with no contingency at all."""
    return model - now >= max(30.0, 0.15 * model)


def flushRecs(changes, plate, used, margin_pct=15, everything=False, cont=None, proven=None):
    """A flush value to try for every filament pair, checked against the slice's own values."""
    pairs = {}
    for ch in changes:
        a, b = ch.get("from_loaded"), ch["to"]
        if a is None or a == b or a >= plate.n or b >= plate.n or not ch.get("mm3"):
            continue
        key = (plate.fmap[b], a, b)
        pairs[key] = pairs.get(key, 0) + 1
    for a in used:
        for b in used:
            if a != b and a < plate.n and b < plate.n and plate.fmap[a] == plate.fmap[b]:
                pairs.setdefault((plate.fmap[b], a, b), 0)
    rows = []
    for (e, a, b), count in pairs.items():
        now = plate.flush_mm3(e, a, b)
        if now <= 0:
            continue
        model, why = vFlushModel(plate, e, a, b)
        model = round(model, 1)
        now = round(now, 1)
        step, pkey = why[0], f"{plate.colours[a]}>{plate.colours[b]}"
        cont = cont or {}
        pv = (proven or {}).get((a, b))
        if pkey in cont.get("by_pair", {}):
            m, m_src = cont["by_pair"][pkey], "pair"
        elif pv is not None:
            m, m_src = 0, "proven"  # printed clean, so used as is
        else:
            m, m_src = 0, "auto"  # Orca's own estimate already has its margins, so none is added on top
        need = pv if pv is not None else model
        action, suggested, capped = flushDecide(now, need, m, m_src != "auto", cap=pv is None, step=1 if m_src in ("pair", "step") else 5)
        if action == "ok" and not everything:
            continue
        mult = plate.mult[e] if plate.blocks else 1.0
        cell_new = int(math.ceil(suggested / mult)) if mult > 0 else int(suggested)
        rows.append({
            "extruder": e, "from_i": a, "to_i": b, "count": count, "action": action, "why": why,
            "now_mm3": round(now), "suggested_mm3": int(suggested), "model_mm3": round(model),
            "cell_now": round(plate.cell(e, a, b)), "cell_new": cell_new, "mult": round(mult, 2),
            "capped": capped, "margin": m, "m_src": m_src, "auto_m": autoCont(why), "step": step, "pkey": pkey, "now_exact": now, "model_exact": model, "gpm": plate.density[b] / 1000.0,
            "proven": pv, "need_mm3": round(need), "floor": round(plate.min_flush(e, a), 1),
            "saving_g": round(plate.mm3_to_g(b, count * (now - suggested)), 2),
        })
    rows.sort(key=lambda r: (r["action"] != "lower", -r["saving_g"], -abs(r["now_mm3"] - r["suggested_mm3"])))
    return rows


def simulate(seq, mapping, plate):
    """Purge (mm3, grams, changes that purge, seconds) for a filament sequence under a grouping."""
    tm = getattr(plate, "times", None) or {}
    caches = [[] for _ in range(plate.extruders)]
    mm3 = grams = secs = 0.0
    purging = 0
    last_e = None
    for i, f in enumerate(seq):
        e = mapping[f]
        slots = caches[e]
        if i and last_e is not None and e != last_e:
            secs += tm.get("switch", 0.0)
        last_e = e
        if f in slots:
            if i and slots[-1] != f:
                secs += tm.get("hotend", 0.0)   # filament already in another hotend of the rack
            slots.remove(f)
            slots.append(f)
            continue
        if len(slots) < plate.caps[e]:
            if i:
                secs += tm.get("load", 0.0) + (tm.get("hotend", 0.0) if slots else 0.0)
            slots.append(f)
            continue
        old = slots.pop(0)
        v = plate.flush_mm3(e, old, f)
        mm3 += v
        grams += plate.mm3_to_g(f, v)
        purging += 1
        secs += tm.get("swap", 0.0) + v / (tm.get("flush_speed") or DEFAULT_FLUSH_SPEED)
        if plate.caps[e] > 1:
            secs += tm.get("hotend", 0.0)
        slots.append(f)
    return mm3, grams, purging, secs


def bestGrouping(seq, plate):
    used = sorted(set(seq))
    current = {f: plate.fmap[f] for f in used}
    base = simulate(seq, current, plate)
    best_map, best = dict(current), base
    combos = plate.extruders ** len(used)
    if combos <= MAX_EXHAUSTIVE:
        def moves(m):
            return sum(1 for f in used if m[f] != current[f])

        for assign in product(range(plate.extruders), repeat=len(used)):
            m = dict(zip(used, assign))
            r = simulate(seq, m, plate)
            # Lower purge wins; on a tie, the grouping that moves fewer filaments.
            if r[1] < best[1] - 1e-9 or (abs(r[1] - best[1]) <= 1e-9 and moves(m) < moves(best_map)):
                best_map, best = m, r
        method = "exhaustive"
    else:  # hill climb from the current grouping
        improved = True
        while improved:
            improved = False
            for f in used:
                for e in range(plate.extruders):
                    if e == best_map[f]:
                        continue
                    m = dict(best_map)
                    m[f] = e
                    r = simulate(seq, m, plate)
                    if r[1] < best[1] - 1e-9:
                        best_map, best, improved = m, r, True
        method = "hill-climb"
    return current, base, best_map, best, method


def analyse(scan, settings=None):
    settings = settings or {}
    changes = scan["changes"]
    used = set(scan["model_e"]) | set(scan["tower_e"]) | {c["to"] for c in changes}
    if scan["initial"] is not None:
        used.add(scan["initial"])
    plate = Plate(scan["cfg"], used, settings.get("hotends_per_extruder", ""))
    model = printerModel(scan["cfg"])
    plate.times = times = changeTimes(scan["cfg"], plate, settings.get("timings") or {})
    fspeed = times["flush_speed"]

    # --- measured flush per change (follows the hotend each T line names, when it names one)
    hot_last = {}
    if scan["initial"] is not None:
        f0 = scan["initial"]
        h0 = scan.get("initial_hotend")
        e0 = plate.fmap[f0] if f0 < plate.n else 0
        hot_last[("h", e0, h0) if h0 is not None else ("e", e0)] = f0
    transitions = {}
    per_obj = {}
    per_fil_flush = {}
    flush_mm3_total = flush_g_total = 0.0
    purging_changes = 0
    for ch in changes:
        b = ch["to"]
        e = plate.fmap[b] if b < plate.n else 0
        key = ("h", e, ch["hotend"]) if ch["hotend"] is not None else ("e", e)
        prev = hot_last.get(key)
        v = plate.flush_mm3(e, prev, b) if prev is not None else 0.0
        hot_last[key] = b
        g = plate.mm3_to_g(b, v)
        ch["mm3"], ch["g"], ch["from_loaded"] = v, g, prev
        flush_mm3_total += v
        flush_g_total += g
        if v > 0:
            purging_changes += 1
            t = transitions.setdefault((prev, b), {"count": 0, "mm3": 0.0, "g": 0.0, "each": v})
            t["count"] += 1
            t["mm3"] += v
            t["g"] += g
        per_fil_flush[b] = per_fil_flush.get(b, 0.0) + g
        o = per_obj.setdefault(ch["obj"] or "Between objects / end", {"changes": 0, "g": 0.0})
        o["changes"] += 1
        o["g"] += g

    model_g = {f: plate.e_to_g(f, e) for f, e in scan["model_e"].items()}
    tower_g = {f: max(0.0, plate.e_to_g(f, e)) for f, e in scan["tower_e"].items()}
    model_total = sum(max(0.0, v) for v in model_g.values())
    tower_total = sum(tower_g.values())
    # Non-Bambu prime towers are where the flush physically goes, so the tower already holds it.
    flush_in_tower = (not scan["is_bbl"]) and tower_total > 0
    waste = tower_total + (0.0 if flush_in_tower else flush_g_total)
    total = model_total + waste

    # --- filaments table
    filaments = []
    for f in sorted(used):
        if f >= plate.n:
            continue
        filaments.append({
            "index": f + 1, "name": plate.names[f], "colour": plate.colours[f], "type": plate.types[f],
            "model_g": round(max(0.0, model_g.get(f, 0.0)), 2), "tower_g": round(tower_g.get(f, 0.0), 2),
            "flush_g": round(per_fil_flush.get(f, 0.0), 2),
            "extruder": plate.ext_label(plate.fmap[f]) if plate.extruders > 1 else "",
            "ext_index": plate.fmap[f],
            "vendor": plate.vendors[f], "orca_cost_kg": plate.cost_kg[f],
            "waste_g": round(tower_g.get(f, 0.0) + (0.0 if flush_in_tower else per_fil_flush.get(f, 0.0)), 2),
        })

    def fil(f):
        if f is None or f >= plate.n:
            return {"index": (f or 0) + 1, "name": "?", "colour": "#888888", "word": "?"}
        return {"index": f + 1, "name": plate.names[f], "colour": plate.colours[f],
                "word": colour_word(plate.colours[f])}

    # --- flush values to try for every pair (model + contingency margin)
    try:
        margin = max(MARGIN_RANGE[0], min(MARGIN_RANGE[1], int(float(settings.get("flush_margin_pct", 15)))))
    except (TypeError, ValueError):
        margin = 15
    cont = settings.get("flush_contingency") or {}
    cal = cal_load()
    cal_printer, cal_nozzle = printerModel(scan["cfg"]), calNozzle(scan["cfg"])
    proven = {}
    for a in sorted(used):
        for b in sorted(used):
            if a != b and a < plate.n and b < plate.n:
                rec = cal["pairs"].get(cal_key(cal_printer, cal_nozzle, plate, a, b))
                if rec and rec.get("status") == "proven" and rec.get("proven"):
                    proven[(a, b)] = float(rec["proven"])
    sugg_rows = flushRecs(changes, plate, sorted(used), margin, cont=cont, proven=proven)
    sugg_by_pair = {}
    for r in sugg_rows:
        sugg_by_pair.setdefault((r["from_i"], r["to_i"]), r)
    suggestions = [dict({k: v for k, v in r.items() if k not in ("from_i", "to_i")},
                        **{"from": fil(r["from_i"]), "to": fil(r["to_i"]),
                           "extruder_label": plate.ext_label(r["extruder"]) if plate.extruders > 1 else ""})
                   for r in sugg_rows[:24]]
    # Every pair, including ones that are fine now, so the page can preview other contingencies live.
    pair_rows = flushRecs(changes, plate, sorted(used), margin, everything=True, cont=cont, proven=proven)
    pair_rows.sort(key=lambda r: -r["count"])
    flush_pairs = [{"extruder": r["extruder"], "from": fil(r["from_i"]), "to": fil(r["to_i"]), "count": r["count"],
                    "why": r["why"], "now": r["now_exact"], "model": r["model_exact"], "mult": r["mult"],
                    "cell_now": r["cell_now"], "gpm": r["gpm"], "step": r["step"], "pkey": r["pkey"],
                    "margin": r["margin"], "m_src": r["m_src"], "auto_m": r["auto_m"], "proven": r["proven"], "floor": r["floor"],
                    "risk": bleed_risk(r["now_exact"], r["need_mm3"]),
                    "cal_key": cal_key(cal_printer, cal_nozzle, plate, r["from_i"], r["to_i"]),
                    "extruder_label": plate.ext_label(r["extruder"]) if plate.extruders > 1 else ""}
                   for r in pair_rows[:400]]
    calibration = {"printer": cal_printer, "nozzle": cal_nozzle, "layers": TEST_LAYERS,
                   "pairs": [dict(cal_public(cal["pairs"].get(p["cal_key"])), key=p["cal_key"], extruder=p["extruder"],
                                  frm=p["from"], to=p["to"], count=p["count"], orca=round(p["model"]), floor=p["floor"],
                                  mult=p["mult"], now=round(p["now"]), risk=p["risk"])
                             for p in flush_pairs]}

    # --- costliest transitions
    trans = []
    for (a, b), t in sorted(transitions.items(), key=lambda kv: -kv[1]["g"])[:10]:
        hint = ""
        if a is not None and b is not None and a < plate.n and b < plate.n:
            if (a, b) in sugg_by_pair:
                r = sugg_by_pair[(a, b)]
                hint = (f"May bleed: recommended {r['suggested_mm3']} mm³" if bleed_risk(r["now_mm3"], r["need_mm3"])
                        else f"Recommended {r['suggested_mm3']} mm³")
        trans.append({"from": fil(a), "to": fil(b), "count": t["count"], "each_mm3": round(t["each"]),
                      "g": round(t["g"], 2), "hint": hint})

    # --- changes caused by single-colour parts sharing layers
    obj_fils_all = {}
    for objs in scan["layer_obj_fils"].values():
        for name, fs in objs.items():
            obj_fils_all.setdefault(name, set()).update(fs)
    avoid_n, avoid_g, avoid_mm3, groups = 0, 0.0, 0.0, {}
    for ch in changes:
        objs = scan["layer_obj_fils"].get(ch["layer"], {})
        if len(objs) < 2 or not all(len(v) == 1 for v in objs.values()):
            continue
        if len(set().union(*objs.values())) < 2:
            continue
        movable = {n: fs for n, fs in objs.items() if len(obj_fils_all.get(n, fs)) == 1}
        fixed = [fs for n, fs in objs.items() if n not in movable]
        if not movable or len(set().union(*fixed)) > 1:
            continue
        avoid_n += 1
        avoid_g += ch["g"]
        avoid_mm3 += ch.get("mm3") or 0.0
        stay = set().union(*fixed)
        for name, fs in movable.items():
            f = next(iter(fs))
            if f not in stay:  # parts already matching the colour that stays don't need to move
                groups.setdefault(f, set()).add(name)
    split_groups = [{"filament": fil(f), "objects": sorted(names)[:12], "more": max(0, len(names) - 12)}
                    for f, names in sorted(groups.items())]

    # --- Z distribution of changes
    n_layers = max(len(scan["layers_z"]), 1)
    per_layer = {}
    per_layer_to = {}  # layer -> {filament changed into (1-based): count}
    for ch in changes:
        if ch["layer"] >= 0:
            per_layer[ch["layer"]] = per_layer.get(ch["layer"], 0) + 1
            by = per_layer_to.setdefault(ch["layer"], {})
            by[ch["to"] + 1] = by.get(ch["to"] + 1, 0) + 1
    bins = min(48, n_layers)
    hist = []
    for i in range(bins):
        lo = i * n_layers // bins
        hi = max(lo, (i + 1) * n_layers // bins - 1)
        count = sum(per_layer.get(L, 0) for L in range(lo, hi + 1))
        by_fil = {}
        for L in range(lo, hi + 1):
            for f, c in per_layer_to.get(L, {}).items():
                by_fil[f] = by_fil.get(f, 0) + c
        z_lo = pick(scan["layers_z"], lo, None)
        z_hi = pick(scan["layers_z"], hi, None)
        hist.append({"from": lo + 1, "to": hi + 1, "z_lo": z_lo, "z_hi": z_hi, "changes": count,
                     "by": [[f, c] for f, c in sorted(by_fil.items())]})
    busiest = sorted(per_layer.items(), key=lambda kv: -kv[1])[:1]
    layers_with_changes = len(per_layer)

    # --- filament timeline: which filaments print on each band of layers, and where changes fall
    tl_bins = max(1, min(240, n_layers))
    lane_bins = {}
    for L, objs in scan["layer_obj_fils"].items():
        if L < 0:
            continue
        b = min(tl_bins - 1, L * tl_bins // n_layers)
        for fs in objs.values():
            for f in fs:
                if f < plate.n:
                    lane_bins.setdefault(f, set()).add(b)
    lanes = []
    for f in sorted(lane_bins):
        runs, start, prev = [], None, None
        for b in sorted(lane_bins[f]):
            if start is None:
                start = prev = b
            elif b == prev + 1:
                prev = b
            else:
                runs.append([start, prev])
                start = prev = b
        if start is not None:
            runs.append([start, prev])
        lanes.append({"f": f + 1, "runs": runs})
    tl_changes = [0] * tl_bins
    for L, c in per_layer.items():
        tl_changes[min(tl_bins - 1, L * tl_bins // n_layers)] += c
    zs = [z for z in scan["layers_z"] if z is not None]
    # Per-layer detail for the timeline's scrubber: Z, filaments printing, and each change there.
    tl_act = [[] for _ in range(n_layers)]
    for L, objs in scan["layer_obj_fils"].items():
        if 0 <= L < n_layers:
            tl_act[L] = sorted({f + 1 for fs in objs.values() for f in fs if f < plate.n})
    tl_pairs = {}
    for ch in changes:
        if 0 <= ch["layer"] < n_layers:
            k = (ch["from_loaded"] + 1 if ch.get("from_loaded") is not None else 0, ch["to"] + 1)
            d = tl_pairs.setdefault(ch["layer"], {})
            d[k] = d.get(k, 0) + 1
    tl_chg = {str(L): [[a, b, c] for (a, b), c in sorted(d.items(), key=lambda kv: -kv[1])] for L, d in tl_pairs.items()}
    tl_z = [round(z, 2) if isinstance(z, (int, float)) else None for z in scan["layers_z"]][:n_layers]
    timeline = {"bins": tl_bins, "lanes": lanes, "changes": tl_changes, "layers": n_layers,
                "z": tl_z, "act": tl_act, "chg": tl_chg,
                "start": (busiest[0][0] if busiest else 0),
                "z_max": max(zs) if zs else None}

    # --- tower printed after the last change
    last_change_layer = max((ch["layer"] for ch in changes), default=-1)
    tower_after = 0.0
    for L, by_f in scan["tower_by_layer"].items():
        if L > last_change_layer >= 0:
            tower_after += sum(plate.e_to_g(f, e) for f, e in by_f.items())

    # --- grouping optimiser for multi-extruder / multi-hotend machines
    grouping = None
    seq = []
    if scan["initial"] is not None:
        seq.append(scan["initial"])
    for ch in changes:
        if not seq or seq[-1] != ch["to"]:
            seq.append(ch["to"])
    seq = [f for f in seq if f < plate.n]
    try:
        change_s = simulate(seq, {f: plate.fmap[f] if f < len(plate.fmap) else 0 for f in set(seq)}, plate)[3] if len(seq) > 1 else 0.0
    except Exception:
        change_s = 0.0
    if (plate.extruders > 1 or max(plate.caps) > 1) and len(set(seq)) > 1 and plate.has_matrix:
        current, base, best_map, best, method = bestGrouping(seq, plate)
        moves = []
        for f in sorted(best_map):
            if best_map[f] == current[f]:
                continue
            alone = dict(current)
            alone[f] = best_map[f]
            ra = simulate(seq, alone, plate)
            moves.append({"filament": fil(f), "from": plate.ext_label(current[f]), "to": plate.ext_label(best_map[f]),
                          "to_index": best_map[f], "alone_g": round(base[1] - ra[1], 2),
                          "alone_s": round(base[3] - ra[3])})
        grouping = {
            "mode": plate.map_mode, "method": method,
            "current_g": round(base[1], 2), "best_g": round(best[1], 2),
            "current_purges": base[2], "best_purges": best[2],
            "saving_g": round(max(0.0, base[1] - best[1]), 2), "moves": moves,
            "current_s": round(base[3]), "best_s": round(best[3]), "saving_s": round(base[3] - best[3]),
            "caps": [plate.ext_label(e) for e in range(plate.extruders)],
            "caps_from_profile": plate.caps_from_profile,
        }

    # --- advice, biggest estimated saving first
    advice = []
    if avoid_n:
        # If every change is avoidable, the whole purge (tower included) goes away.
        split_saving = waste if avoid_n == len(changes) else avoid_g
        advice.append({
            "kind": "split", "saving_g": round(split_saving, 1),
            "saving_s": round(avoid_n * times["swap"] + avoid_mm3 / fspeed),
            "title": f"Split single-colour parts: about {avoid_n} change{'s' if avoid_n != 1 else ''} avoidable",
            "detail": ("These changes only happen because single-colour parts share the plate. "
                       "Give them their own plate, or print By object."),
            "groups": split_groups,
        })
    if grouping and grouping["moves"] and grouping["saving_g"] >= max(1.0, 0.05 * grouping["current_g"]):
        auto = grouping["mode"].lower().startswith("auto for flush")
        advice.append({
            "kind": "grouping", "saving_g": grouping["saving_g"], "saving_s": grouping["saving_s"],
            "title": f"Regroup filaments across extruders: about {grouping['saving_g']:.1f} g less flush",
            "detail": (("Orca's Auto For Flush may be weighing things Purgatory can't see. " if auto else
                        f"Grouping is set to {grouping['mode'] or 'not set'}. Try Auto For Flush, or move these by hand. ")
                       + "Make sure each filament is loaded on that side."),
            "moves": grouping["moves"],
        })
    if tower_after >= 2.0:
        advice.append({
            "kind": "tower", "saving_g": round(tower_after, 1),
            "title": f"{tower_after:.1f} g of prime tower above the last colour change",
            "detail": (f"The tower keeps printing after the last colour change (layer {last_change_layer + 1}). "
                       "Turn on 'No sparse layers' if your profile has it."),
        })
    used_lower = [r for r in suggestions if r["count"] and r["action"] == "lower"]
    used_raise = [r for r in suggestions if r["count"] and r["action"] == "raise" and bleed_risk(r["now_mm3"], r["need_mm3"])]
    if used_lower:
        total_saving = round(sum(r["saving_g"] for r in used_lower), 1)
        for r in used_lower:
            r["saving_s"] = round(r["count"] * max(0.0, r["now_mm3"] - r["suggested_mm3"]) / fspeed)
        n = len(used_lower)
        advice.append({
            "kind": "flush", "saving_g": total_saving, "saving_s": sum(r["saving_s"] for r in used_lower),
            "title": f"Lower {n} flush value{'s' if n != 1 else ''}: about {total_saving:.1f} g less",
            "detail": ("These swaps flush more than they need. Try the recommended values, then check for streaks."
                       + (" Calibrated swaps use your proven values." if proven else "")),
            "flush": used_lower,
        })
    if used_raise:
        n = len(used_raise)
        advice.append({
            "kind": "flush_low", "saving_g": None,
            "title": f"{n} flush value{'s' if n != 1 else ''} may be too low",
            "detail": "These may not flush enough, so the old colour could show. Keep them if they already print clean.",
            "flush": used_raise,
        })
    flags = [str(scan["cfg"].get(k, "0")).strip() for k in ("flush_into_infill", "flush_into_support", "flush_into_objects")]
    if flush_g_total >= 5 and all(v in ("0", "false", "") for v in flags):
        advice.append({
            "kind": "infill", "saving_g": None,
            "title": "Flush into infill or support is off",
            "detail": "Turn on \"Flush into objects' infill\" to hide some of each purge inside the part.",
        })
    if plate.prime_mode.lower() == "fast":
        advice.append({"kind": "note", "saving_g": None, "title": "Fast purge mode is on",
                       "detail": "Real purge will be a bit lower than shown."})

    saving_by_fil = {}
    for r in used_lower:
        t_i = r["to"]["index"]
        saving_by_fil[t_i] = round(saving_by_fil.get(t_i, 0.0) + r["saving_g"], 2)
    footer_changes = scan["footer"].get("total filament change")
    print_s = scan.get("print_s") or scan.get("m73_s")
    # Overview total: the flush cuts plus the best regrouping. They barely overlap (one changes how
    # much each change flushes, the other how many changes flush), so they're added, but labelled "up to".
    t_flush = next((a["saving_s"] for a in advice if a["kind"] == "flush"), 0)
    t_group = next((a["saving_s"] for a in advice if a["kind"] == "grouping"), 0)
    t_split = next((a["saving_s"] for a in advice if a["kind"] == "split"), 0)
    time_info = {
        "print_s": print_s, "print_src": scan.get("print_src") or ("M73" if scan.get("m73_s") else None),
        "change_s": round(change_s),
        "saving_s": max(0, t_flush) + max(0, t_group), "split_s": t_split,
        "load_s": times["load"], "unload_s": times["unload"], "switch_s": times["switch"],
        "hotend_s": times["hotend"], "flush_speed": round(fspeed, 1), "src": times["src"],
        "profile": {k: round(v, 1) for k, v in times["profile"].items()}, "profile_src": times["profile_src"],
    }
    return {
        "ok": True, "version": PLUGIN_VERSION,
        "printer": scan["cfg"].get("printer_settings_id", "").strip('"'), "printer_model": model,
        "is_bbl": scan["is_bbl"], "flush_in_tower": flush_in_tower, "has_matrix": plate.has_matrix,
        "changes": len(changes), "purging_changes": purging_changes,
        "footer_changes": int(footer_changes) if (footer_changes or "").isdigit() else None,
        "model_g": round(model_total, 2), "tower_g": round(tower_total, 2), "flush_g": round(flush_g_total, 2),
        "waste_g": round(waste, 2), "waste_pct": round(100.0 * waste / total, 1) if total > 0 else 0.0,
        "layers": n_layers, "layers_with_changes": layers_with_changes,
        "busiest_layer": ({"layer": busiest[0][0] + 1, "changes": busiest[0][1],
                           "z": pick(scan["layers_z"], busiest[0][0], None)} if busiest else None),
        "filaments": filaments, "transitions": trans,
        "objects": [{"name": k, "changes": v["changes"], "g": round(v["g"], 2)}
                    for k, v in sorted(per_obj.items(), key=lambda kv: -kv[1]["changes"])[:12]],
        "histogram": hist, "timeline": timeline, "saving_by_fil": saving_by_fil, "advice": advice, "grouping": grouping,
        "time": time_info,
        "extruders": plate.extruders, "flush_source": plate.flush_source,
        "flush_suggestions": suggestions, "flush_pairs": flush_pairs, "flush_margin_pct": margin, "calibration": calibration,
        "flush_contingency": {"by_step": dict(cont.get("by_step", {})), "by_pair": dict(cont.get("by_pair", {}))}, "filament_slots": plate.nf,
        "bambu_dual": plate.extruders == 2 and str(scan["cfg"].get("printer_model", "")).startswith("Bambu Lab"),
    }


# Printer link (opt in, read only)

LINK_FILE = TAB_ICON_FILE.parent / "printer_link.json"
LINK_KINDS = ("off", "bambu", "klipper", "octoprint")
BAMBU_PORT = 8883
LINK_TIMEOUT = 5          # seconds per HTTP request / socket connect step
LINK_IDLE = 90.0          # close the link this long after the tab last asked for it
LINK_PING = 15.0
LINK_DEAD = 35.0
LINK_RETRY = (2.0, 5.0, 15.0, 30.0)
MR_POLL = 4.0
MR_POLL_PRINTING = 1.0     # faster while printing with Happy Hare, so change phases can be timed
PUSHALL = '{"pushing": {"sequence_id": "0", "command": "pushall"}}'

_link = {"cfg": None, "running": None, "status": "off", "error": "", "seen": 0.0, "thread": None,
         "stop": None, "data": {}, "time": 0.0, "lock": threading.RLock()}


class LinkAuthError(Exception):
    pass


class LinkTopicError(Exception):
    pass


def _int(value, default=-1):
    try:
        return int(str(value).strip())
    except ValueError:
        return default


def _hex6(value):
    text = str(value or "").strip().lstrip("#")
    return "#" + text[:6].upper() if re.fullmatch(r"[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?", text) else ""


def link_clean(d):
    d = d if isinstance(d, dict) else {}
    kind = d.get("kind") if d.get("kind") in LINK_KINDS else "off"
    host = str(d.get("host") or "").strip()[:80]
    host_re = r"[A-Za-z0-9.\-]+" if kind == "bambu" else r"(https?://)?[A-Za-z0-9.\-]+(:\d{1,5})?/?"
    if not re.fullmatch(host_re, host):
        host = ""
    serial = re.sub(r"[^A-Za-z0-9]", "", str(d.get("serial") or ""))[:32] if kind == "bambu" else ""
    code = re.sub(r"\s", "", str(d.get("code") or ""))[:64]
    return {"kind": kind, "host": host, "serial": serial, "code": code}


def link_load():
    if _link["cfg"] is None:
        try:
            _link["cfg"] = link_clean(json.loads(LINK_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            _link["cfg"] = link_clean({})
    return dict(_link["cfg"])


def link_save(d):
    """Save the link settings."""
    old = link_load()
    d = dict(d) if isinstance(d, dict) else {}
    if not str(d.get("code") or "").strip() and str(d.get("host") or "").strip() == old["host"]:
        d["code"] = old["code"]
    new = link_clean(d)
    try:
        LINK_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = LINK_FILE.with_suffix(".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # holds the access code
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(new, fh)
        os.replace(tmp, LINK_FILE)
    except OSError:
        log.exception("Could not save the printer link settings")
        return False
    with _link["lock"]:
        _link["cfg"] = new
        _link["error"] = ""
        _link["running"] = None  # a fresh save always gets a fresh attempt
        if new != _link["running"]:
            _link["data"] = {}
    return True


def link_public(cfg):
    return {"kind": cfg["kind"], "host": cfg["host"], "serial": cfg["serial"], "has_code": bool(cfg["code"])}


def link_wanted(cfg):
    return cfg["kind"] != "off" and bool(cfg["host"]) and (bool(cfg["code"]) or cfg["kind"] == "klipper")


# --- Bambu Lab: MQTT over TLS on the local network ---------------------------------------------

def _mqtt_len(size):
    out = bytearray()
    while True:
        digit, size = size % 128, size // 128
        out.append(digit | (128 if size else 0))
        if not size:
            return bytes(out)


def _mqtt_str(text):
    raw = text.encode("utf-8")
    return struct.pack("!H", len(raw)) + raw


def _mqtt_packet(first, body):
    return bytes([first]) + _mqtt_len(len(body)) + body


def _mqtt_connect(user, password):
    body = _mqtt_str("MQTT") + b"\x04\xc2" + struct.pack("!H", 60)
    body += _mqtt_str("purgatory-" + os.urandom(4).hex()) + _mqtt_str(user) + _mqtt_str(password)
    return _mqtt_packet(0x10, body)


def _mqtt_subscribe(topic, packet_id):
    return _mqtt_packet(0x82, struct.pack("!H", packet_id) + _mqtt_str(topic) + b"\x00")


def _mqtt_publish(topic, payload):
    return _mqtt_packet(0x30, _mqtt_str(topic) + payload.encode("utf-8"))


def _mqtt_exact(sock, size):
    data = b""
    deadline = time.monotonic() + 15
    while len(data) < size:
        try:
            chunk = sock.recv(size - len(data))
        except socket.timeout:
            if time.monotonic() > deadline:
                raise
            continue
        if not chunk:
            raise ConnectionError("The printer closed the connection")
        data += chunk
    return data


def _mqtt_read(sock):
    """Next packet as (type byte, body), or None on timeout."""
    try:
        first = sock.recv(1)
    except socket.timeout:
        return None
    if not first:
        raise ConnectionError("The printer closed the connection")
    size, shift = 0, 0
    while True:
        digit = _mqtt_exact(sock, 1)[0]
        size += (digit & 127) << shift
        shift += 7
        if not digit & 128 or shift > 21:
            break
    return first[0], _mqtt_exact(sock, size) if size else b""


_tls_ctx = []


def _tls():
    # Printers use self-signed certificates, so (like Bambu Studio and Orca) nothing is verified.
    if not _tls_ctx:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        _tls_ctx.append(ctx)
    return _tls_ctx[0]


def _cert_serial(sock):
    """Serial from the printer certificate's subject CN."""
    found = ""
    for part in (sock.getpeercert(binary_form=True) or b"").split(b"\x06\x03\x55\x04\x03")[1:]:
        if len(part) > 2 and part[1] < 128:
            val = part[2:2 + part[1]].decode("ascii", "ignore")
            if re.fullmatch(r"[A-Za-z0-9]{8,32}", val):
                found = val
    return found


def bambu_apply(data, doc):
    """Merge one MQTT report (full or partial) into data."""
    rep = doc.get("print") if isinstance(doc, dict) else None
    if not isinstance(rep, dict):
        return False
    units = data.setdefault("units", {})
    ext = data.setdefault("ext", {})
    ams = rep.get("ams")
    for unit in (ams.get("ams") if isinstance(ams, dict) else None) or []:
        if not isinstance(unit, dict) or _int(unit.get("id")) < 0:
            continue
        u = units.setdefault(_int(unit["id"]), {"trays": {}})
        if "info" in unit:
            u["info"] = unit["info"]
        for tray in unit.get("tray") or []:
            if not isinstance(tray, dict) or _int(tray.get("id")) < 0:
                continue
            if set(tray) <= {"id"}:
                u["trays"].pop(_int(tray["id"]), None)
            else:
                u["trays"].setdefault(_int(tray["id"]), {}).update(tray)
    vts = [rep.get("vt_tray")] if isinstance(rep.get("vt_tray"), dict) else []
    vts += [v for v in (rep.get("vir_slot") or []) if isinstance(v, dict)]
    for vt in vts:
        vid = _int(vt.get("id"), 254)
        if set(vt) <= {"id"}:
            ext.pop(vid, None)
        else:
            ext.setdefault(vid, {}).update(vt)
    dev = rep.get("device")
    ex = dev.get("extruder") if isinstance(dev, dict) else None
    if isinstance(ex, dict) and isinstance(ex.get("info"), list) and ex["info"]:
        data["nozzles"] = len(ex["info"])
    for key in ("gcode_state", "subtask_name", "stg_cur"):
        if key in rep:
            data[key] = rep[key]
    return True


def _bambu_side(nozzle_id, nozzles):
    """Printer nozzle id -> Orca extruder index on a two-nozzle Bambu (best effort)."""
    if nozzles != 2 or nozzle_id not in (0, 1):
        return None
    return 1 - nozzle_id


def _bambu_tray(label, unit, tray, side):
    kind = str(tray.get("tray_type") or "").strip()
    colour = _hex6(tray.get("tray_color"))
    remain = tray.get("remain")
    return {"id": label, "unit": unit, "type": kind, "name": str(tray.get("tray_sub_brands") or kind).strip(),
            "colour": colour or "#888888", "empty": not kind,
            "remain": remain if isinstance(remain, (int, float)) and 0 <= remain <= 100 else None,
            "extruder": side, "tools": None}


def bambu_slots(data):
    nozzles = data.get("nozzles") or 1
    slots = []
    for uid in sorted(data.get("units", {})):
        u = data["units"][uid]
        try:
            nozzle = (int(str(u.get("info", "")), 16) >> 8) & 0xF if u.get("info") not in (None, "") else None
        except ValueError:
            nozzle = None
        side = _bambu_side(nozzle, nozzles)
        if uid >= 128:
            unit = f"AMS HT {uid - 127}"
            slots.append(_bambu_tray(f"HT{uid - 127}", unit, u["trays"].get(0, {}), side))
        else:
            letter = chr(65 + uid) if uid < 26 else str(uid + 1)
            for i in range(4):
                slots.append(_bambu_tray(f"{letter}{i + 1}", f"AMS {letter}", u["trays"].get(i, {}), side))
    for vid in sorted(data.get("ext", {})):
        side = _bambu_side(0 if vid == 255 else 1, nozzles) if nozzles == 2 else None
        name = "External spool" + ({0: " (left)", 1: " (right)"}.get(side, "") if side is not None else "")
        slots.append(_bambu_tray("Ext" if nozzles != 2 else ("Ext-L" if side == 0 else "Ext-R"), name,
                                 data["ext"][vid], side))
    return slots


def bambuSession(cfg, stop):
    with socket.create_connection((cfg["host"], BAMBU_PORT), timeout=8) as raw:
        with _tls().wrap_socket(raw, server_hostname=cfg["host"]) as sock:
            serial = cfg["serial"]
            if not serial:
                try:
                    serial = _cert_serial(sock)
                except (OSError, ValueError):
                    serial = ""
            sock.settimeout(5)
            sock.sendall(_mqtt_connect("bblp", cfg["code"]))
            packet = _mqtt_read(sock)
            if not packet or packet[0] >> 4 != 2 or len(packet[1]) < 2:
                raise ConnectionError("The printer didn't accept the connection")
            if packet[1][1] in (4, 5):
                raise LinkAuthError("The printer refused the access code")
            if packet[1][1] != 0:
                raise ConnectionError("The printer refused the connection")
            sock.sendall(_mqtt_subscribe(f"device/{serial or '+'}/report", 1))
            asked = set()
            if serial:
                sock.sendall(_mqtt_publish(f"device/{serial}/request", PUSHALL))
                asked.add(serial)
            _set_status("waiting")
            ping = heard = time.monotonic()
            while _link_active() and not stop.is_set():
                packet = _mqtt_read(sock)
                now = time.monotonic()
                if packet:
                    heard = now
                elif now - heard > LINK_DEAD:
                    raise ConnectionError("The printer stopped answering")
                if packet and packet[0] >> 4 == 9 and 128 in packet[1][2:]:
                    raise LinkTopicError("The printer refused the status topic: check the serial number")
                if packet and packet[0] >> 4 == 3:
                    body = packet[1]
                    size = struct.unpack("!H", body[:2])[0]
                    topic = body[2:2 + size].decode("utf-8", "replace")
                    dev_id = topic.split("/")[1] if topic.count("/") >= 2 else ""
                    try:
                        doc = json.loads(body[2 + size:])
                    except ValueError:
                        continue
                    with _link["lock"]:
                        was = _link["data"].get("gcode_state")
                        if bambu_apply(_link["data"], doc):
                            _link["time"] = time.time()
                            _link["status"] = "live"
                        state, job = _link["data"].get("gcode_state"), _link["data"].get("subtask_name")
                        stage = _link["data"].get("stg_cur")
                    if state == "FINISH" and was not in (None, "FINISH"):
                        histPrintDone(job)
                    try:
                        measPhase(BAMBU_STAGE.get(_int(stage)), state == "RUNNING")
                    except Exception:
                        log.exception("Measuring a filament change failed")
                    if dev_id and dev_id not in asked:  # serial wasn't known: ask the printer that spoke
                        asked.add(dev_id)
                        sock.sendall(_mqtt_publish(f"device/{dev_id}/request", PUSHALL))
                if time.monotonic() - ping > LINK_PING:
                    sock.sendall(b"\xc0\x00")  # PINGREQ
                    ping = time.monotonic()


# --- Klipper: Moonraker HTTP GETs ---------------------------------------------------------------

def mr_base(host):
    host = host.strip().rstrip("/")
    return host if re.match(r"https?://", host) else "http://" + host


def mr_get(cfg, path):
    head = {"X-Api-Key": cfg["code"]} if cfg.get("code") else {}
    req = urllib.request.Request(mr_base(cfg["host"]) + path, headers=head, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=LINK_TIMEOUT, context=_tls()) as resp:
            doc = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise LinkAuthError("Moonraker refused the API key") from exc
        raise
    res = doc.get("result") if isinstance(doc, dict) else None
    if not isinstance(res, dict):
        raise ValueError("Not a Moonraker reply")
    return res


def _mr_colour(value):
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            nums = [float(v) for v in value[:3]]
        except (TypeError, ValueError):
            return ""
        k = 255 if max(nums) <= 1 else 1
        return "#" + "".join(f"{max(0, min(255, round(n * k))):02X}" for n in nums)
    return _hex6(value)


def mr_gates(mmu):
    """Happy Hare gates as slots, each with the tools mapped to it."""
    def at(key, i):
        v = mmu.get(key)
        return v[i] if isinstance(v, list) and i < len(v) else None

    ttg = mmu.get("ttg_map") if isinstance(mmu.get("ttg_map"), list) else []
    count = _int(mmu.get("num_gates"), 0) or len(mmu.get("gate_status") or [])
    slots = []
    for i in range(min(count, 32)):
        kind = str(at("gate_material", i) or "").strip()
        colour = _mr_colour(at("gate_color_rgb", i)) or _hex6(at("gate_color", i))
        slots.append({"id": f"Gate {i}", "unit": "MMU", "type": kind,
                      "name": str(at("gate_filament_name", i) or kind).strip(), "colour": colour or "#888888",
                      "empty": _int(at("gate_status", i)) == 0, "remain": None, "extruder": None,
                      "tools": [t for t, g in enumerate(ttg) if _int(g) == i] if ttg else [i]})
    return slots


def mr_lanes(lanes):
    """AFC (Box Turtle) lanes as slots (best effort: field names from AFC's Moonraker status)."""
    slots = []
    for name, st in lanes:
        st = st if isinstance(st, dict) else {}
        tool = re.fullmatch(r"T(\d+)", str(st.get("map") or ""))
        loaded = bool(st.get("prep") or st.get("load"))
        kind = str(st.get("material") or "").strip()
        slots.append({"id": name, "unit": str(st.get("unit") or "AFC"), "type": kind, "name": kind,
                      "colour": _hex6(st.get("color")) or "#888888", "empty": not loaded, "remain": None,
                      "extruder": None, "tools": [int(tool.group(1))] if tool else []})
    return slots


def klipperSession(cfg, stop):
    mr_get(cfg, "/server/info")
    objs = mr_get(cfg, "/printer/objects/list").get("objects") or []
    heads = len([o for o in objs if re.fullmatch(r"extruder\d*", str(o))])
    lane_objs = [o for o in objs if re.match(r"AFC_(stepper|lane|hybrid) ", str(o))]
    with _link["lock"]:
        _link["data"] = {"heads": heads}
    while _link_active() and not stop.is_set():
        slots, source, mmu = [], "", {}
        if "mmu" in objs:
            mmu = (mr_get(cfg, "/printer/objects/query?mmu").get("status") or {}).get("mmu") or {}
            slots, source = mr_gates(mmu), "Happy Hare"
        elif lane_objs:
            q = "&".join(urllib.parse.quote(o) for o in lane_objs)
            status = mr_get(cfg, "/printer/objects/query?" + q).get("status") or {}
            slots, source = mr_lanes([(o.split(" ", 1)[1], status.get(o)) for o in lane_objs]), "AFC"
        try:   # only for the savings history: never let it stop the slot updates
            ps = (mr_get(cfg, "/printer/objects/query?print_stats").get("status") or {}).get("print_stats") or {}
        except Exception:
            ps = {}
        with _link["lock"]:
            was = _link["data"].get("print_state")
            _link["data"].update(slots=slots, source=source, print_state=ps.get("state"))
        if ps.get("state") == "complete" and was not in (None, "complete"):
            histPrintDone(ps.get("filename"))
        printing = ps.get("state") == "printing"
        if "mmu" in objs:
            try:
                measPhase(HH_ACTION.get(str(mmu.get("action") or "").strip().lower()), printing)
            except Exception:
                log.exception("Measuring a filament change failed")
        with _link["lock"]:
            _link["data"].update(slots=slots, source=source)
            _link["time"] = time.time()
            _link["status"] = "live"
        stop.wait(MR_POLL_PRINTING if ("mmu" in objs and printing) else MR_POLL)


# --- OctoPrint: REST API GETs ---------------------------------------------------------------------

OP_POLL = 5.0


def op_get(cfg, path):
    req = urllib.request.Request(mr_base(cfg["host"]) + path, headers={"X-Api-Key": cfg["code"]}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=LINK_TIMEOUT, context=_tls()) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise LinkAuthError("OctoPrint refused the API key") from exc
        if exc.code == 409:   # printer not connected to OctoPrint
            return {"_offline": True}
        raise
    doc = json.loads(body) if body.strip() else {}
    if not isinstance(doc, dict):
        raise ValueError("Not an OctoPrint reply")
    return doc


def opSession(cfg, stop):
    ver = op_get(cfg, "/api/version")
    if "api" not in ver and "server" not in ver:
        raise ValueError("That address doesn't look like OctoPrint")
    tools = 1
    try:
        prof = op_get(cfg, "/api/printerprofiles").get("profiles") or {}
        cur = next((p for p in prof.values() if isinstance(p, dict) and p.get("current")), None) or \
            next((p for p in prof.values() if isinstance(p, dict) and p.get("default")), None) or {}
        tools = max(1, _int((cur.get("extruder") or {}).get("count"), 1))
    except (LinkAuthError, ):
        raise
    except Exception:
        pass
    with _link["lock"]:
        _link["data"] = {"heads": tools, "version": str(ver.get("server") or "")[:20]}
    while _link_active() and not stop.is_set():
        job = op_get(cfg, "/api/job")
        state = str(job.get("state") or ("Offline" if job.get("_offline") else ""))
        f = (job.get("job") or {}).get("file") or {}
        name = f.get("display") or f.get("name") or ""
        done = _num((job.get("progress") or {}).get("completion"))
        with _link["lock"]:
            was = _link["data"].get("print_state")
            _link["data"].update(print_state=state, job=name, completion=done)
            _link["time"] = time.time()
            _link["status"] = "live"
        printing = state.startswith("Printing")
        if was and was.startswith("Printing") and not printing and state.startswith(("Operational", "Finishing")) \
                and done is not None and done >= 99.5:
            histPrintDone(name)
        stop.wait(OP_POLL)


# --- Link manager ---------------------------------------------------------------------------------

def _set_status(status, error=""):
    with _link["lock"]:
        _link["status"] = status
        _link["error"] = error


def _link_active():
    return time.monotonic() - _link["seen"] < LINK_IDLE


def _link_run(cfg, stop):
    fails = 0
    session = {"bambu": bambuSession, "octoprint": opSession}.get(cfg["kind"], klipperSession)
    while _link_active() and not stop.is_set():
        _set_status("connecting")
        start = time.monotonic()
        try:
            session(cfg, stop)
        except LinkAuthError as exc:
            _set_status("auth", str(exc))
            log.warning("Printer link: %s", exc)
            return
        except LinkTopicError as exc:
            _set_status("serial", str(exc))
            log.warning("Printer link: %s", exc)
            return
        except Exception as exc:  # network trouble: retry with back-off
            fails = 0 if time.monotonic() - start > LINK_DEAD else fails + 1
            _set_status("unreachable" if fails else "connecting", str(exc))
            log.warning("Printer link stopped: %s", exc)
            stop.wait(LINK_RETRY[min(fails, len(LINK_RETRY) - 1)])
    if not stop.is_set():
        _set_status("idle")


def _link_sync():
    """Start, restart or stop the link thread to match the saved settings."""
    with _link["lock"]:
        cfg = link_load()
        th = _link["thread"]
        alive = th is not None and th.is_alive()
        if not link_wanted(cfg):
            if alive:
                _link["stop"].set()
            _link.update(thread=None, running=None, status="off" if cfg["kind"] == "off" else "setup", data={})
            return
        if cfg == _link["running"] and (alive or _link["status"] in ("auth", "serial")):
            return  # running, or refused: wait for new settings instead of retrying a bad code
        if alive:
            _link["stop"].set()
        stop = threading.Event()
        th = threading.Thread(target=_link_run, args=(cfg, stop), daemon=True, name="purgatory-link")
        _link.update(thread=th, stop=stop, running=cfg, status="connecting", error="")
        th.start()


def link_stop():
    with _link["lock"]:
        if _link["stop"] is not None:
            _link["stop"].set()


def linkSnap():
    with _link["lock"]:
        cfg = link_load()
        data = _link["data"]
        if cfg["kind"] == "bambu":
            slots = bambu_slots(data)
            note = ""
        elif cfg["kind"] == "klipper":
            slots = list(data.get("slots") or [])
            note = ("" if slots or _link["status"] != "live" else
                    f"Klipper reports {data.get('heads') or 1} toolhead{'s' if (data.get('heads') or 1) != 1 else ''} "
                    "but not what filament is in them (no Happy Hare or AFC found).")
        elif cfg["kind"] == "octoprint":
            slots = []
            n = data.get("heads") or 1
            st = data.get("print_state") or ""
            job = data.get("job") or ""
            note = ("" if _link["status"] != "live" else
                    f"OctoPrint{' ' + data['version'] if data.get('version') else ''}: {st or 'connected'}"
                    + (f", {job}" + (f" ({data['completion']:.0f}%)" if isinstance(data.get('completion'), (int, float)) and st.startswith('Printing') else "") if job else "")
                    + f". It reports {n} tool{'s' if n != 1 else ''} but not what filament is loaded, so only finished prints are tracked.")
        else:
            slots, note = [], ""
        return {"link": link_public(cfg), "status": _link["status"], "error": _link["error"],
                "age": round(time.time() - _link["time"]) if _link["time"] else None,
                "slots": slots, "note": note, "source": data.get("source", "")}


# --- Matching the slice against what's loaded --------------------------------------------------

def _type_key(t):
    return re.sub(r"[\s_\-]+", "", str(t or "")).upper()


def _colour_dist(a, b):
    ra, rb = rgb01(a), rgb01(b)
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(ra, rb))) / math.sqrt(3)


def match_loaded(report, snap):
    """For each filament in the slice, the loaded slot that fits it best and what's off about it."""
    if not report or not snap["slots"]:
        return []
    slots = [s for s in snap["slots"] if not s["empty"]]
    tool_mapped = any(s.get("tools") for s in snap["slots"])
    dual = bool(report.get("bambu_dual"))
    rows = []
    for f in report.get("filaments", []):
        idx = f["index"] - 1
        best, by = None, "colour"
        if tool_mapped:  # Klipper MMU: tool Tn is the slice's filament n, so the gate is known
            mapped = [s for s in snap["slots"] if idx in (s.get("tools") or [])]
            best, by = (mapped[0] if mapped else None), "tool"
        elif slots:
            def score(s):
                d = _colour_dist(f["colour"], s["colour"])
                t = 0.0 if not f["type"] or not s["type"] or _type_key(f["type"]) == _type_key(s["type"]) else 0.5
                side = 0.05 if dual and s["extruder"] is not None and s["extruder"] != f.get("ext_index") else 0.0
                return d + t + side
            best = min(slots, key=score)
        row = {"filament": {k: f[k] for k in ("index", "name", "colour", "type")}, "slot": best, "by": by,
               "status": "ok", "notes": []}
        if best is None or best["empty"]:
            row["status"] = "missing"
            row["notes"].append(f"Nothing loaded for T{idx}" if by == "tool" else "Not loaded")
        else:
            d = _colour_dist(f["colour"], best["colour"])
            if f["type"] and best["type"] and _type_key(f["type"]) != _type_key(best["type"]):
                row["status"] = "type"
                row["notes"].append(f"Slot has {best['type']}, slice uses {f['type']}")
            if d > 0.25:
                row["status"] = "colour" if row["status"] == "ok" else row["status"]
                row["notes"].append("Colour is quite different" if by == "tool" else "No close colour loaded")
            elif d > 0.08:
                row["notes"].append("Colour is close, not exact")
            if dual and best["extruder"] is not None and f.get("ext_index") is not None \
                    and best["extruder"] != f["ext_index"]:
                if row["status"] == "ok":
                    row["status"] = "side"
                row["notes"].append(f"Orca puts it on the {'left' if f['ext_index'] == 0 else 'right'} nozzle, "
                                    f"but it's loaded on the {'left' if best['extruder'] == 0 else 'right'}")
            if best.get("remain") is not None and best["remain"] <= 10:
                if row["status"] == "ok":
                    row["status"] = "low"
                row["notes"].append(f"Only about {best['remain']}% left on the spool")
        rows.append(row)
    return rows


def linkMsg():
    snap = linkSnap()
    last = _state.get("last")
    report = last["report"] if last else None
    matches = match_loaded(report, snap)
    moves = []
    grouping = (report or {}).get("grouping") or {}
    if report and report.get("bambu_dual") and snap["link"]["kind"] == "bambu" and grouping.get("moves"):
        for m in grouping["moves"]:
            sides = sorted({s["extruder"] for s in snap["slots"] if not s["empty"] and s["extruder"] is not None
                            and _colour_dist(s["colour"], m["filament"]["colour"]) <= 0.08})
            moves.append({"filament": m["filament"]["index"], "to_index": m.get("to_index"),
                          "loaded_sides": sides, "alone_s": m.get("alone_s")})
    problems = sum(1 for r in matches if r["status"] != "ok")
    return {"type": "live", "snap": snap, "matches": matches, "moves": moves, "problems": problems}


# Applying flush suggestions: a copy of the project with the new Flushing volumes


# Costs

PRICE_FILE = _data_dir() / "prices.json"
CURRENCIES = {"GBP": "£", "EUR": "€", "USD": "$", "AUD": "A$", "CAD": "C$", "NZD": "NZ$", "JPY": "¥",
              "CNY": "¥", "CHF": "CHF ", "SEK": "kr ", "NOK": "kr ", "DKK": "kr ", "PLN": "zł ", "INR": "₹"}
_prices = {"cfg": None}


def price_clean(d):
    d = d if isinstance(d, dict) else {}
    cur = str(d.get("currency") or "GBP").strip().upper()
    over = {}
    for k, v in (d.get("overrides") or {}).items():
        if not isinstance(v, dict):
            continue
        if isinstance(v.get("price"), (int, float)) and 0 <= v["price"] < 1e6:
            over[str(k)[:300]] = {"price": float(v["price"])}
    return {"currency": cur if cur in CURRENCIES else "GBP", "overrides": over}


def price_load():
    if _prices["cfg"] is None:
        try:
            _prices["cfg"] = price_clean(json.loads(PRICE_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            _prices["cfg"] = price_clean({})
    return dict(_prices["cfg"])


def price_save(d):
    new = price_clean(d)
    try:
        PRICE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PRICE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(new, indent=2), encoding="utf-8")
        os.replace(tmp, PRICE_FILE)
    except OSError:
        log.exception("Could not save the cost settings")
    _prices["cfg"] = new
    return new


def fil_key(f):
    """Overrides follow the filament profile and colour, so they carry over to the next slice."""
    return f"{f.get('name', '')}|{str(f.get('colour', '')).upper()}"


def _num(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and n > 0 else None


def costsMsg():
    """Prices and costs for the last report, for the Costs tab and the Overview card."""
    pc = price_load()
    last = _state.get("last")
    cur = pc["currency"]
    msg = {"type": "costs", "settings": {"currency": cur}, "currency": cur, "symbol": CURRENCIES.get(cur, cur + " "),
           "rows": [], "total": None}
    if not last:
        return msg
    r = last["report"]
    sums = {"model": 0.0, "waste": 0.0, "save": 0.0}
    priced = 0
    for f in r.get("filaments", []):
        key = fil_key(f)
        ov = pc["overrides"].get(key, {})
        price, src = None, ""
        if "price" in ov:
            price, src = ov["price"], "Typed in"
        elif _num(f.get("orca_cost_kg")):
            price, src = float(f["orca_cost_kg"]), "Filament profile"
        model_g = f.get("model_g") or 0.0
        waste_g = f.get("waste_g") or 0.0
        save_g = (r.get("saving_by_fil") or {}).get(str(f["index"])) or (r.get("saving_by_fil") or {}).get(f["index"]) or 0.0
        row = {"index": f["index"], "name": f["name"], "colour": f["colour"], "type": f.get("type", ""), "key": key,
               "price_kg": round(price, 2) if price is not None else None, "source": src, "typed": "price" in ov,
               "orca_cost_kg": f.get("orca_cost_kg"), "model_g": model_g, "waste_g": waste_g,
               "model_cost": None, "waste_cost": None, "save_cost": None}
        if price is not None:
            priced += 1
            row["model_cost"] = round(model_g * price / 1000.0, 4)
            row["waste_cost"] = round(waste_g * price / 1000.0, 4)
            row["save_cost"] = round(save_g * price / 1000.0, 4)
            sums["model"] += row["model_cost"]
            sums["waste"] += row["waste_cost"]
            sums["save"] += row["save_cost"]
        msg["rows"].append(row)
    if priced:
        msg["total"] = {"model": round(sums["model"], 2), "waste": round(sums["waste"], 2),
                        "all": round(sums["model"] + sums["waste"], 2), "save": round(sums["save"], 2),
                        "complete": priced == len(msg["rows"]), "priced": priced}
    return msg


def priceUpdate(data):
    """Apply one change from the Costs tab and return the new message."""
    pc = price_load()
    act = data.get("act")
    if act == "settings":
        if "currency" in data:
            pc["currency"] = data["currency"]
        price_save(pc)
    elif act == "override":
        key = str(data.get("key") or "")
        over = dict(pc["overrides"])
        if data.get("price") not in (None, ""):
            p = _num(data.get("price"))
            if p is not None:
                over[key] = {"price": p}
        else:
            over.pop(key, None)
        pc["overrides"] = over
        price_save(pc)
    return costsMsg()


PROJECT_CONFIG = "Metadata/project_settings.config"
COPY_SUFFIX = " (Purgatory flush)"


def _fmt_num(v):
    return str(int(round(v))) if abs(v - round(v)) < 1e-9 else f"{v:g}"


def writeFlushCopy(src, dst, cells, nf_expected):
    """Copy the 3MF at src to dst with the given flush cells changed."""
    import zipfile
    with zipfile.ZipFile(src) as zin:
        try:
            doc = json.loads(zin.read(PROJECT_CONFIG).decode("utf-8"))
        except KeyError:
            raise ValueError("The project copy has no project settings to edit.")
        changed = _setFlush(doc, cells, nf_expected)
        tmp = Path(str(dst) + ".part")
        with zipfile.ZipFile(tmp, "w") as zout:
            for item in zin.infolist():
                data = json.dumps(doc, indent=4).encode("utf-8") if item.filename == PROJECT_CONFIG else zin.read(item)
                zout.writestr(item, data, compress_type=item.compress_type)
    os.replace(tmp, dst)
    return changed


def _setFlush(doc, cells, nf_expected):
    """Set flush cells in a parsed project_settings.config."""
    colours = doc.get("filament_colour")
    nf = len(colours) if isinstance(colours, list) else len(split_list(colours))
    if nf != nf_expected:
        raise ValueError(f"The project now has {nf} filaments but the slice had {nf_expected}. "
                         "Slice again, then apply.")
    raw = doc.get("flush_volumes_matrix")
    as_list = isinstance(raw, list)
    vals = [float(v) for v in (raw if as_list else split_list(raw))]
    if nf == 0 or len(vals) < nf * nf:
        raise ValueError("The project has no flushing volumes table to edit.")
    blocks = len(vals) // (nf * nf)
    changed = []
    for e, a, b, v in cells:
        if not (0 <= a < nf and 0 <= b < nf) or a == b:
            raise ValueError(f"Filament {a + 1} → {b + 1} isn't in the project's flushing table.")
        i = (e if e < blocks else 0) * nf * nf + a * nf + b
        old = vals[i]
        vals[i] = float(v)
        changed.append((e, a, b, old, float(v)))
    doc["flush_volumes_matrix"] = [_fmt_num(v) for v in vals] if as_list else ",".join(_fmt_num(v) for v in vals)
    return changed


def cellsFromReport(report, picks):
    """Turn the page's ticked pairs into flush cells, worked out from the last report."""
    by_key = {(r["extruder"], r["from"]["index"], r["to"]["index"]): r for r in report.get("flush_suggestions", [])}
    if report.get("flush_pairs"):
        by_key = {}
        for r in report["flush_pairs"]:
            pv = r.get("proven")
            src = r.get("m_src", "auto")
            action, sug, _ = flushDecide(r["now"], pv if pv is not None else r["model"], r.get("margin", 0),
                                          src != "auto", cap=pv is None, step=1 if src in ("pair", "step") else 5)
            if action != "ok":
                mult = r["mult"] or 1.0
                by_key[(r["extruder"], r["from"]["index"], r["to"]["index"])] = {
                    "cell_new": int(math.ceil(sug / mult)) if mult > 0 else int(sug)}
    cells = []
    for p in picks if isinstance(picks, list) else []:
        try:
            key = (int(p[0]), int(p[1]), int(p[2]))
        except (TypeError, ValueError, IndexError):
            continue
        r = by_key.get(key)
        if r:
            cells.append((key[0], key[1] - 1, key[2] - 1, r["cell_new"]))
    return cells


def flush_apply(picks):
    """Runs on the UI thread (export_3mf_copy needs it)."""
    last = _state.get("last")
    if not last:
        return {"type": "flush_applied", "ok": False, "text": "Slice a plate first."}
    report = last["report"]
    cells = cellsFromReport(report, picks)
    if not cells:
        return {"type": "flush_applied", "ok": False, "text": "Tick at least one flush value to apply."}
    host = getattr(orca, "host", None)
    plater = host.plater() if callable(getattr(host, "plater", None)) else None
    export = getattr(plater, "export_3mf_copy", None)
    if not callable(export):
        return {"type": "flush_applied", "ok": False,
                "text": "This version of OrcaSlicer can't hand plugins a copy of the project, so the values "
                        "can't be applied automatically. Type them into Flushing volumes instead."}
    try:
        proj = str(plater.project_path() or "") if callable(getattr(plater, "project_path", None)) else ""
    except Exception:
        proj = ""
    folder = Path(proj).parent if proj else Path.home()
    stem = Path(proj).stem if proj else (_state.get("title") or "Project")
    stem = re.sub(r'[<>:"/\\|?*]+', "_", stem.replace(COPY_SUFFIX, "")).strip() or "Project"
    dst = folder / f"{stem}{COPY_SUFFIX}.3mf"
    tmp = folder / f".{stem}.purgatory-export.3mf"
    try:
        export(str(tmp))
        changed = writeFlushCopy(tmp, dst, cells, report.get("filament_slots") or 0)
    except ValueError as exc:
        return {"type": "flush_applied", "ok": False, "text": str(exc)}
    except Exception as exc:
        log.exception("Applying flush values failed")
        return {"type": "flush_applied", "ok": False, "text": f"Couldn't write the project copy: {exc}"}
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    log.info("Wrote %d flush values to %s", len(changed), dst)
    return {"type": "flush_applied", "ok": True, "path": str(dst), "count": len(changed),
            "changes": [{"from": a + 1, "to": b + 1, "old": round(o), "new": round(n)} for _, a, b, o, n in changed],
            "text": (f"Saved a copy of your project with {len(changed)} new flush value"
                     f"{'s' if len(changed) != 1 else ''}. Open it in OrcaSlicer (File ▸ Open project) and "
                     "slice. Your original project is unchanged.")}


# Flush test print

TEST_SUFFIX = " (Purgatory flush test)"
TEST_MAX_BANDS = 10
TEST_W, TEST_D = 20.0, 14.0   # block footprint, mm: each colour gets half the width
TEST_LAYERS = 5               # per block: the bottom layer follows the previous block, the other 4 give 2 swaps each way
CAL_SUFFIX = " (Purgatory calibration)"
TEST_EDGE = 12.0              # mm kept clear round the bed edge
TEST_MIN_GAP = 10.0           # mm, closest the blocks go when the bed is too small for the full clearance


def _box(x0, y0, z0, x1, y1, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    t = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return v, t


def _num_list(v):
    return [float(x) for x in (v if isinstance(v, list) else split_list(v)) if RE_NUM.fullmatch(str(x).strip())]


def testLayer(doc):
    """Thickest layer the nozzle prints well (3/4 of its width, within the printer's limit), so tests are quick and easy to read."""
    noz = (_num_list(doc.get("nozzle_diameter")) or [0.4])[0] or 0.4
    lh = 0.75 * noz
    mx = _num_list(doc.get("max_layer_height"))
    if mx and mx[0] > 0:
        lh = min(lh, min(mx))
    return math.floor(lh / 0.02 + 1e-9) * 0.02 or 0.2


def test_layout(doc, bands):
    """One block per band in a grid that fits the bed, centred. Block 1 is front left."""
    lh = (_num_list(doc.get("layer_height")) or [0.2])[0] or 0.2
    band_h = round(TEST_LAYERS * lh, 4)
    area = doc.get("printable_area") or ["0x0", "256x0", "256x256", "0x256"]
    pts = [tuple(float(c) for c in str(p).split("x")) for p in (area if isinstance(area, list) else split_list(area))
           if re.fullmatch(r"-?[\d.]+x-?[\d.]+", str(p).strip())]
    xs, ys = [p[0] for p in pts] or [0, 256], [p[1] for p in pts] or [0, 256]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    bw, bh, n = x1 - x0 - 2 * TEST_EDGE, y1 - y0 - 2 * TEST_EDGE, len(bands)
    want = max(TEST_MIN_GAP, (_num_list(doc.get("extruder_clearance_radius")) or [40.0])[0])
    fit = None
    gap = want
    while fit is None and gap >= TEST_MIN_GAP:  # widest gap (up to the printer's clearance) that fits every block on the bed
        best = None
        for cols in range(1, n + 1):
            rows = -(-n // cols)
            w, h = (cols - 1) * (TEST_W + gap) + TEST_W, (rows - 1) * (TEST_D + gap) + TEST_D
            if w <= bw and h <= bh and (best is None or max(w, h) < best[0]):
                best = (max(w, h), cols, rows)
        if best:
            fit = (gap,) + best[1:]
        gap -= 1
    gap, cols, rows = fit or (TEST_MIN_GAP, max(1, int((bw - TEST_W) // (TEST_W + TEST_MIN_GAP)) + 1), 0)
    rows = -(-n // cols)
    px, py = TEST_W + gap, TEST_D + gap
    cx, cy = (x0 + x1) / 2 - (cols - 1) * px / 2, (y0 + y1) / 2 - (rows - 1) * py / 2
    spots = [(cx + (i % cols) * px, cy + (i // cols) * py) for i in range(n)]
    return spots, band_h, lh, gap < want




def buildTest(src, dst, bands, cells, nf_expected, names):
    """Write the flush test project."""
    import zipfile
    from xml.sax.saxutils import escape, quoteattr
    with zipfile.ZipFile(src) as zin:
        try:
            doc = json.loads(zin.read(PROJECT_CONFIG).decode("utf-8"))
        except KeyError:
            raise ValueError("The project copy has no project settings to use.")
        changed = _setFlush(doc, cells, nf_expected) if cells else []
        doc["print_sequence"] = "by object"   # each block finishes before the next, so a band only ever swaps its own pair
        doc["enable_prime_tower"] = "0"       # Orca won't do a prime tower in by-object printing
        doc["timelapse_type"] = "0"           # traditional: smooth timelapse needs a prime tower and adds a park move every layer
        doc["sparse_infill_pattern"] = "grid"  # quicker than gyroid
        doc["layer_height"] = doc["initial_layer_print_height"] = f"{testLayer(doc):.2f}"  # flush volume doesn't depend on layer height
        app = "OrcaSlicer-" + str(getattr(orca, "__version__", "") or "2.6.0")
        try:
            m = re.search(r'<metadata name="Application">([^<]+)</metadata>', zin.read("3D/3dmodel.model").decode("utf-8", "replace"))
            app = m.group(1) if m else app
        except KeyError:
            pass
        keep = {n: zin.read(n) for n in zin.namelist()
                if n.startswith("Metadata/") and n.endswith(".config")
                and n not in (PROJECT_CONFIG, "Metadata/model_settings.config", "Metadata/slice_info.config")}
    spots, band_h, _, tight = test_layout(doc, bands)
    if tight:
        log.info("Test blocks spaced closer than the printer's clearance to fit the bed")
    parts, objs = [], []   # parts: (id, name, extruder, mesh); objs: (id, name, part ids, x, y)
    for i, (a, b) in enumerate(bands):
        ids = []
        for side, f in ((0, a), (1, b)):
            xa = -TEST_W / 2 + side * TEST_W / 2
            ids.append(len(parts) + 1)
            parts.append((len(parts) + 1, f"{'Left' if side == 0 else 'Right'}: {names[f]}", f + 1,
                          _box(xa, -TEST_D / 2, 0, xa + TEST_W / 2, TEST_D / 2, band_h)))
        objs.append((2 * len(bands) + i + 1, f"Block {i + 1}", ids) + spots[i])
    ns = ('xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
          'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
          'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"')
    sub = ['<?xml version="1.0" encoding="UTF-8"?>', f'<model unit="millimeter" xml:lang="en-US" {ns}>',
           ' <metadata name="BambuStudio:3mfVersion">1</metadata>', " <resources>"]
    for pid, _, _, (vs, ts) in parts:
        sub.append(f'  <object id="{pid}" p:UUID="{pid:08x}-81cb-4c03-9d28-80fed5dfa1dc" type="model"><mesh><vertices>')
        sub += [f'<vertex x="{vx:.4f}" y="{vy:.4f}" z="{vz:.4f}"/>' for vx, vy, vz in vs]
        sub.append("</vertices><triangles>")
        sub += [f'<triangle v1="{t0}" v2="{t1}" v3="{t2}"/>' for t0, t1, t2 in ts]
        sub.append("</triangles></mesh></object>")
    sub += [" </resources>", " <build/>", "</model>"]
    main = ['<?xml version="1.0" encoding="UTF-8"?>', f'<model unit="millimeter" xml:lang="en-US" {ns}>',
            f' <metadata name="Application">{escape(app)}</metadata>', ' <metadata name="BambuStudio:3mfVersion">1</metadata>',
            ' <metadata name="Title">Purgatory flush test</metadata>', " <resources>"]
    for oid, _, ids, _, _ in objs:
        main += [f'  <object id="{oid}" p:UUID="{oid:08x}-61cb-4c03-9d28-80fed5dfa1dc" type="model">', "   <components>"]
        main += [f'    <component p:path="/3D/Objects/object_1.model" objectid="{pid}" p:UUID="{oid:04x}{pid:04x}-b206-40ff-9872-83e8017abed1" '
                 'transform="1 0 0 0 1 0 0 0 1 0 0 0"/>' for pid in ids]
        main += ["   </components>", "  </object>"]
    main += [" </resources>", ' <build p:UUID="2c7c17d8-22b5-4d84-8835-1976022ea369">']
    main += [f'  <item objectid="{oid}" p:UUID="{oid:08x}-b1ec-4553-aec9-835e5b724bb4" transform="1 0 0 0 1 0 0 0 1 {x:.3f} {y:.3f} 0" printable="1"/>'
             for oid, _, _, x, y in objs]
    main += [" </build>", "</model>"]
    ident = "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"
    pname = {pid: (name, ext) for pid, name, ext, _ in parts}
    ms = ['<?xml version="1.0" encoding="UTF-8"?>', "<config>"]
    for oid, oname, ids, _, _ in objs:
        ms += [f'  <object id="{oid}">', f'    <metadata key="name" value={quoteattr(oname)}/>', '    <metadata key="extruder" value="1"/>']
        for pid in ids:
            ms += [f'    <part id="{pid}" subtype="normal_part">', f'      <metadata key="name" value={quoteattr(pname[pid][0])}/>',
                   f'      <metadata key="matrix" value="{ident}"/>', f'      <metadata key="extruder" value="{pname[pid][1]}"/>', "    </part>"]
        ms.append("  </object>")
    ms += ["  <plate>", '    <metadata key="plater_id" value="1"/>', '    <metadata key="plater_name" value="Flush test"/>',
           '    <metadata key="locked" value="false"/>']
    for n, (oid, _, _, _, _) in enumerate(objs):
        ms += ["    <model_instance>", f'      <metadata key="object_id" value="{oid}"/>',
               '      <metadata key="instance_id" value="0"/>', f'      <metadata key="identify_id" value="{n + 1}"/>', "    </model_instance>"]
    ms += ["  </plate>", "</config>"]
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                               '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                               '<Default Extension="png" ContentType="image/png"/><Default Extension="gcode" ContentType="text/x.gcode"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
        "3D/3dmodel.model": "\n".join(main),
        "3D/_rels/3dmodel.model.rels": '<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                       '<Relationship Target="/3D/Objects/object_1.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
        "3D/Objects/object_1.model": "\n".join(sub),
        PROJECT_CONFIG: json.dumps(doc, indent=4),
        "Metadata/model_settings.config": "\n".join(ms),
    }
    tmp = Path(str(dst) + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in files.items():
            zout.writestr(name, data)
        for name, data in keep.items():
            zout.writestr(name, data)
    os.replace(tmp, dst)
    return changed, band_h


def groupBands(bands):
    """Blocks that share a colour sit next to each other, with that colour on the same (right) side."""
    left, out = list(bands), []
    while left:
        cnt = {}
        for a, b in left:
            cnt[a] = cnt.get(a, 0) + 1
            cnt[b] = cnt.get(b, 0) + 1
        c = max(cnt, key=lambda k: (cnt[k], -k))
        grp = sorted(((b if a == c else a, c) for a, b in left if c in (a, b)))
        out += grp
        left = [x for x in left if c not in x]
    return out


def test_bands(picks):
    """Unordered colour pairs from the ticked swaps, in the order ticked, at most TEST_MAX_BANDS."""
    bands = []
    for p in picks if isinstance(picks, list) else []:
        try:
            a, b = int(p[1]) - 1, int(p[2]) - 1
        except (TypeError, ValueError, IndexError):
            continue
        if a != b and a >= 0 and b >= 0 and (a, b) not in bands and (b, a) not in bands:
            bands.append((a, b))
    return bands[:TEST_MAX_BANDS]


def flush_test(picks):
    """Runs on the UI thread (export_3mf_copy needs it)."""
    last = _state.get("last")
    if not last:
        return {"type": "flush_tested", "ok": False, "text": "Slice a plate first."}
    report = last["report"]
    bands = test_bands(picks)
    if not bands:
        return {"type": "flush_tested", "ok": False, "text": "Tick at least one colour swap to test."}
    bands = groupBands(bands)
    in_test = set(bands) | {(b, a) for a, b in bands}
    cells = [c for c in cellsFromReport(report, picks) if (c[1], c[2]) in in_test]
    host = getattr(orca, "host", None)
    plater = host.plater() if callable(getattr(host, "plater", None)) else None
    export = getattr(plater, "export_3mf_copy", None)
    if not callable(export):
        return {"type": "flush_tested", "ok": False,
                "text": "This version of OrcaSlicer can't hand plugins a copy of the project, so the test print can't be made."}
    try:
        proj = str(plater.project_path() or "") if callable(getattr(plater, "project_path", None)) else ""
    except Exception:
        proj = ""
    folder = Path(proj).parent if proj else Path.home()
    stem = Path(proj).stem if proj else (_state.get("title") or "Project")
    stem = re.sub(r'[<>:"/\\|?*]+', "_", stem.replace(COPY_SUFFIX, "").replace(TEST_SUFFIX, "")).strip() or "Project"
    dst = folder / f"{stem}{TEST_SUFFIX}.3mf"
    tmp = folder / f".{stem}.purgatory-test.3mf"
    names = {f["index"] - 1: f["name"] for f in report.get("filaments", [])}
    pairs = {(p["from"]["index"] - 1, p["to"]["index"] - 1): p for p in report.get("flush_pairs", [])}
    for a, b in bands:
        names.setdefault(a, f"Filament {a + 1}")
        names.setdefault(b, f"Filament {b + 1}")
    try:
        export(str(tmp))
        changed, band_h = buildTest(tmp, dst, bands, cells, report.get("filament_slots") or 0, names)
    except ValueError as exc:
        return {"type": "flush_tested", "ok": False, "text": str(exc)}
    except Exception as exc:
        log.exception("Making the flush test failed")
        return {"type": "flush_tested", "ok": False, "text": f"Couldn't write the test project: {exc}"}
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    new = {(a, b): n for _, a, b, _, n in changed}

    def val(a, b):
        mult = (pairs.get((a, b)) or {}).get("mult") or 1.0
        if (a, b) in new:
            return {"mm3": round(new[(a, b)] * mult), "new": True}
        p = pairs.get((a, b))
        return {"mm3": round(p["now"]) if p else None, "new": False}
    key = [{"band": i + 1, "a": a + 1, "b": b + 1, "ab": val(a, b), "ba": val(b, a)} for i, (a, b) in enumerate(bands)]
    log.info("Wrote a %d-band flush test to %s", len(bands), dst)
    return {"type": "flush_tested", "ok": True, "path": str(dst), "bands": key, "band_mm": round(band_h, 2),
            "text": (f"Saved a test project with {len(bands)} block{'s' if len(bands) != 1 else ''}. Open it in OrcaSlicer "
                     "(File ▸ Open project), slice and print it. If a block sits off the plate, press A to arrange. Your original project is unchanged.")}


# Flush calibration

CAL_FILE = _data_dir() / "calibration.json"
CAL_START = 0.70       # first test at this share of Orca's value
CAL_STEP = 0.15        # each clean result steps down by this share of Orca's value
CAL_GAP = 25.0         # mm3: stop when the edge is known this closely
CAL_MAX_TESTS = 4      # tests per direction before settling on what's known
CAL_MIN_FLOOR = 60.0   # mm3, when the slice gives no nozzle volume


def _r5(v):
    return int(5 * round(float(v) / 5))


def calNozzle(cfg):
    d = pick(floats(cfg.get("nozzle_diameter")), 0, None)
    return f"{d:g}" if d else "?"


def _fil_id(plate, f):
    return "/".join([(plate.types[f] or "?").strip().upper(), (plate.vendors[f] or "?").strip().lower(), plate.colours[f]])


def cal_key(printer, nozzle, plate, a, b):
    return f"{printer}|{nozzle}|{_fil_id(plate, a)}>{_fil_id(plate, b)}"


def _cal_blank():
    return {"version": 1, "pairs": {}, "pending": None}


def cal_load():
    try:
        d = json.loads(CAL_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _cal_blank()
    if not isinstance(d, dict):
        return _cal_blank()
    out = _cal_blank()
    pairs = d.get("pairs") if isinstance(d.get("pairs"), dict) else {}
    out["pairs"] = {str(k)[:300]: v for k, v in pairs.items() if isinstance(v, dict)}
    out["pending"] = d.get("pending") if isinstance(d.get("pending"), dict) else None
    return out


def cal_save(d):
    try:
        CAL_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = CAL_FILE.with_suffix(".part")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.replace(tmp, CAL_FILE)
    except OSError:
        log.exception("Could not save calibration to %s", CAL_FILE)


def cal_new(orca_mm3, floor, info=None):
    floor = max(CAL_MIN_FLOOR, float(floor or 0))
    orca_mm3 = float(orca_mm3)
    rec = {"orca": round(orca_mm3, 1), "floor": round(floor, 1), "tests": [], "status": "testing",
           "next": max(_r5(floor + 2.5), _r5(CAL_START * orca_mm3)), "proven": None, "source": "tested"}
    if info:
        rec.update(info)
    if orca_mm3 <= floor + CAL_GAP:  # Orca already flushes little more than the nozzle holds
        rec.update(status="no_cut", next=None)
    return rec


def cal_step(rec):
    """Work out what's next for one record from its tests."""
    vOrca, F = float(rec["orca"]), float(rec["floor"])
    tests = [t for t in rec.get("tests", []) if t.get("result") in ("clean", "bleed")]
    cleans = [float(t["value"]) for t in tests if t["result"] == "clean"]
    lo = min(cleans) if cleans else None
    bleeds = [float(t["value"]) for t in tests if t["result"] == "bleed" and (lo is None or float(t["value"]) < lo)]
    hi = max(bleeds) if bleeds else None
    upper = lo if lo is not None else vOrca

    def done():
        if lo is not None:
            rec.update(status="proven", proven=lo, next=None)
        else:
            rec.update(status="no_cut", proven=None, next=None)
        return rec
    if hi is None:
        if lo is not None and lo <= F + 2.5:
            return done()
        nxt = max(_r5(F + 2.5), _r5(upper - CAL_STEP * vOrca))
        if nxt >= upper:
            return done()
    else:
        if upper - hi < CAL_GAP:
            return done()
        nxt = _r5((hi + upper) / 2)
        if not hi < nxt < upper:
            return done()
    if len(tests) >= CAL_MAX_TESTS:
        return done()
    rec.update(status="testing", next=nxt, proven=None)
    return rec


def cal_public(rec):
    if not rec:
        return {"status": "new", "tests_n": 0}
    tests = rec.get("tests") or []
    return {"status": rec.get("status", "testing"), "next": rec.get("next"), "proven": rec.get("proven"),
            "tests_n": len(tests), "last": (tests[-1] if tests else None), "source": rec.get("source", "tested")}


def _cal_names(report):
    return {f["index"] - 1: f for f in report.get("filaments", [])}


def cal_test(keys):
    """Make a calibration test print for the chosen pairs."""
    last = _state.get("last")
    if not last:
        return {"type": "cal_tested", "ok": False, "text": "Slice a plate first."}
    report = last["report"]
    calr = report.get("calibration") or {}
    by_key = {p["key"]: p for p in calr.get("pairs", [])}
    keys = [k for k in (keys if isinstance(keys, list) else []) if isinstance(k, str) and k in by_key]
    if not keys:
        return {"type": "cal_tested", "ok": False, "text": "Tick at least one colour swap to calibrate."}
    cal = cal_load()
    by_pair = {(p["frm"]["index"], p["to"]["index"]): p["key"] for p in calr.get("pairs", [])}
    todo = []
    for k in keys:  # each band shows both directions, so test the way back too when it's free
        p = by_key[k]
        for kk in (k, by_pair.get((p["to"]["index"], p["frm"]["index"]))):
            if kk and kk not in todo and (kk == k or cal["pairs"].get(kk, {}).get("status", "testing") == "testing"):
                todo.append(kk)
    bands, cells, info = [], [], []
    for k in todo:
        p = by_key[k]
        a, b = p["frm"]["index"] - 1, p["to"]["index"] - 1
        rec = cal["pairs"].get(k)
        if rec is None or rec.get("status") in ("proven", "no_cut"):
            if rec is not None and rec.get("status") in ("proven", "no_cut"):
                continue  # finished pairs are re-tested only after "Test again"
            rec = cal["pairs"][k] = cal_new(p["orca"], p["floor"], {
                "printer": calr.get("printer"), "nozzle": calr.get("nozzle"),
                "from": {"name": p["frm"]["name"], "colour": p["frm"]["colour"]},
                "to": {"name": p["to"]["name"], "colour": p["to"]["colour"]}})
        if rec.get("status") != "testing" or not rec.get("next"):
            continue
        band = (b, a) if (b, a) in bands else (a, b)
        if band not in bands:
            if len(bands) >= TEST_MAX_BANDS:
                continue
            bands.append(band)
        mult = p.get("mult") or 1.0
        cells.append((p["extruder"], a, b, int(math.ceil(float(rec["next"]) / mult)) if mult > 0 else int(rec["next"])))
        info.append({"key": k, "a": a + 1, "b": b + 1, "value": rec["next"]})
    if not bands:
        return {"type": "cal_tested", "ok": False, "text": "The ticked swaps are already calibrated. Use Test again on a swap to start it over."}
    bands = groupBands(bands)
    host = getattr(orca, "host", None)
    plater = host.plater() if callable(getattr(host, "plater", None)) else None
    export = getattr(plater, "export_3mf_copy", None)
    if not callable(export):
        return {"type": "cal_tested", "ok": False,
                "text": "This version of OrcaSlicer can't hand plugins a copy of the project, so the test print can't be made."}
    try:
        proj = str(plater.project_path() or "") if callable(getattr(plater, "project_path", None)) else ""
    except Exception:
        proj = ""
    folder = Path(proj).parent if proj else Path.home()
    stem = Path(proj).stem if proj else (_state.get("title") or "Project")
    stem = re.sub(r'[<>:"/\\|?*]+', "_", stem.replace(COPY_SUFFIX, "").replace(TEST_SUFFIX, "").replace(CAL_SUFFIX, "")).strip() or "Project"
    tid = time.strftime("%Y%m%d-%H%M%S")
    dst = folder / f"{stem}{CAL_SUFFIX} {tid}.3mf"
    tmp = folder / f".{stem}.purgatory-cal.3mf"
    names = {i: f["name"] for i, f in _cal_names(report).items()}
    for a, b in bands:
        names.setdefault(a, f"Filament {a + 1}")
        names.setdefault(b, f"Filament {b + 1}")
    try:
        export(str(tmp))
        _, band_h = buildTest(tmp, dst, bands, cells, report.get("filament_slots") or 0, names)
    except ValueError as exc:
        return {"type": "cal_tested", "ok": False, "text": str(exc)}
    except Exception as exc:
        log.exception("Making the calibration test failed")
        return {"type": "cal_tested", "ok": False, "text": f"Couldn't write the test project: {exc}"}
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    fils = _cal_names(report)

    def fil(i):
        f = fils.get(i, {})
        return {"index": i + 1, "name": f.get("name", f"Filament {i + 1}"), "colour": f.get("colour", "#888888")}
    vals = {(x["a"], x["b"]): x for x in info}
    pend = {"id": tid, "made": time.strftime("%Y-%m-%d %H:%M"), "path": str(dst), "band_mm": round(band_h, 2),
            "printer": calr.get("printer"), "nozzle": calr.get("nozzle"), "bands": []}
    for i, (a, b) in enumerate(bands):
        ab, ba = vals.get((a + 1, b + 1)), vals.get((b + 1, a + 1))
        pend["bands"].append({"band": i + 1, "a": fil(a), "b": fil(b),
                              # a -> b shows on the right half (colour b), b -> a on the left (colour a)
                              "ab": {"key": ab["key"], "value": ab["value"]} if ab else None,
                              "ba": {"key": ba["key"], "value": ba["value"]} if ba else None})
    cal["pending"] = pend
    cal_save(cal)
    log.info("Wrote a %d-band calibration test to %s", len(bands), dst)
    return {"type": "cal_tested", "ok": True, "path": str(dst),
            "text": (f"Saved a calibration test with {len(bands)} block{'s' if len(bands) != 1 else ''}. Open it in OrcaSlicer "
                     "(File ▸ Open project), slice and print it, then mark each block below. If a block sits off the plate, press A to arrange. "
                     "Your original project is unchanged.")}


def cal_mark(cal, marks):
    """Record the results of the pending test."""
    pend = cal.get("pending")
    if not pend:
        return 0
    n = 0
    when = time.strftime("%Y-%m-%d")
    for band in pend.get("bands", []):
        m = (marks or {}).get(str(band["band"])) or {}
        for side in ("ab", "ba"):
            t, res = band.get(side), m.get(side)
            if not t or res not in ("clean", "bleed"):
                continue
            rec = cal["pairs"].get(t["key"])
            if not rec:
                continue
            rec.setdefault("tests", []).append({"value": t["value"], "result": res, "date": when, "test": pend.get("id")})
            cal_step(rec)
            n += 1
    cal["pending"] = None
    return n


def cal_export(cal):
    pairs = {k: {kk: v for kk, v in r.items() if kk != "next"} for k, r in cal["pairs"].items()
             if r.get("status") in ("proven", "no_cut")}
    return json.dumps({"purgatory_calibration": 1, "exported": time.strftime("%Y-%m-%d"), "pairs": pairs}, indent=1)


def cal_import(cal, text):
    """Merge proven values from an export."""
    try:
        d = json.loads(text) if isinstance(text, str) else None
    except ValueError:
        d = None
    if not isinstance(d, dict) or not isinstance(d.get("pairs"), dict):
        raise ValueError("That file isn't a Purgatory calibration export.")
    added = 0
    for k, r in d["pairs"].items():
        if not isinstance(r, dict) or r.get("status") != "proven":
            continue
        try:
            v, o, f = float(r["proven"]), float(r["orca"]), float(r.get("floor") or CAL_MIN_FLOOR)
        except (KeyError, TypeError, ValueError):
            continue
        mine = cal["pairs"].get(str(k))
        if mine and mine.get("source", "tested") == "tested" and mine.get("tests"):
            continue
        rec = {"orca": o, "floor": f, "tests": [], "status": "proven", "proven": max(v, f), "next": None,
               "source": "imported", "imported": time.strftime("%Y-%m-%d")}
        for kk in ("printer", "nozzle", "from", "to"):
            if kk in r:
                rec[kk] = r[kk]
        cal["pairs"][str(k)[:300]] = rec
        added += 1
    return added


def calMsg(note=""):
    cal = cal_load()
    rows = []
    for k, r in sorted(cal["pairs"].items(), key=lambda kv: kv[0]):
        tests = r.get("tests") or []
        rows.append({"key": k, "printer": r.get("printer") or k.split("|")[0], "nozzle": r.get("nozzle") or "",
                     "from": r.get("from") or {}, "to": r.get("to") or {}, "orca": r.get("orca"),
                     "status": r.get("status"), "proven": r.get("proven"), "next": r.get("next"),
                     "tests": tests[-CAL_MAX_TESTS * 2:], "source": r.get("source", "tested"),
                     "date": (tests[-1]["date"] if tests else r.get("imported"))})
    return {"type": "calibration", "pending": cal["pending"], "pairs": rows,
            "note": note, "file": str(CAL_FILE)}


def calAction(data):
    """Everything the Calibrate tab asks for except making the test (that needs the UI thread)."""
    act = data.get("act")
    cal = cal_load()
    changed = False
    note = ""
    extra = {}
    if act == "mark":
        n = cal_mark(cal, data.get("marks") if isinstance(data.get("marks"), dict) else {})
        cal_save(cal)
        changed = True
        note = f"Saved {n} result{'s' if n != 1 else ''}." if n else "Nothing was marked, so the test was cleared."
    elif act == "discard":
        cal["pending"] = None
        cal_save(cal)
        note = "Test discarded."
    elif act == "retest":
        k = str(data.get("key", ""))
        r = cal["pairs"].get(k)
        if r:
            cal["pairs"][k] = cal_new(r["orca"], r.get("floor"), {kk: r[kk] for kk in ("printer", "nozzle", "from", "to") if kk in r})
            cal_save(cal)
            changed, note = True, "Starting that swap over from 70% of Orca's value."
    elif act == "forget":
        k = str(data.get("key", ""))
        if cal["pairs"].pop(k, None) is not None:
            cal_save(cal)
            changed, note = True, "Removed."
    elif act == "export":
        text = cal_export(cal)
        dst = CAL_FILE.with_name("purgatory-calibration-export.json")
        try:
            dst.write_text(text, encoding="utf-8")
            note = f"Saved {dst}"
        except OSError:
            note = ""
        extra["export"] = text
    elif act == "import":
        try:
            n = cal_import(cal, data.get("text"))
        except ValueError as exc:
            return dict(calMsg(str(exc)), changed=False)
        cal_save(cal)
        changed = bool(n)
        note = (f"Imported {n} proven value{'s' if n != 1 else ''}. Your own tested values were kept."
                if n else "Nothing new to import.")
    return dict(calMsg(note), changed=changed, **extra)


# Page

PAGE = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<link rel="icon" href="__LOGO__">
<style>
  :root { --bg: var(--orca-bg, #fff); --fg: var(--orca-fg, #222); --muted: var(--orca-muted, #777);
          --border: var(--orca-border, #ddd); --accent: #7E86F0;
          --accent-fg: #fff; --card: transparent;
          --ok: #2FA36B; --warn: #E8932A; --band: linear-gradient(90deg, #8FD3FF, #9DB8FF 40%, #B49CFF 75%, #E9D9A6);
          --font: var(--orca-font, Roboto, -apple-system, "Segoe UI", "Noto Sans", Arial, sans-serif); }
  html, body { margin: 0; background: var(--bg); color: var(--fg);
               font: 13px/1.45 var(--font); }
  .wrap { padding: 16px 20px 32px; max-width: 1180px; }
  header { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; }
  header img.logo { width: 34px; height: 34px; flex-shrink: 0; }
  header h2 { margin: 0; font-size: 18px; font-weight: 700; letter-spacing: -.01em; }
  header .sub { color: var(--muted); font-size: 12px; }
  header .grow { flex: 1; }
  /* Orca injects its own button styles, so these carry extra weight to keep the theme's accent. */
  html body button { background: var(--accent); color: var(--accent-fg); border: 1px solid var(--accent); border-radius: 6px;
           padding: 5px 12px; font: inherit; cursor: pointer; }
  html body button:hover, html body button:focus-visible, html body button:active { background: var(--accent); color: var(--accent-fg); border-color: var(--accent); filter: brightness(1.1); }
  html body button:disabled { opacity: .5; cursor: default; filter: none; }
  html body .nav button, html body .nav button:hover, html body .nav button:active,
  html body :is(.chart-seg, .sp-nav) button:not(.on), html body :is(.chart-seg, .sp-nav) button:not(.on):hover,
  html body #ap .seg button:not(.on), html body #ap .seg button:not(.on):hover,
  html body .linkbtn, html body .linkbtn:hover, html body .htab .rm, html body .htab .rm:hover { background: transparent; border-color: transparent; filter: none; }
  html body :is(.chart-seg, .sp-nav) button:not(.on), html body #ap .seg button:not(.on) { color: var(--muted); }
  html body :is(.chart-seg, .sp-nav) button:not(.on):hover, html body #ap .seg button:not(.on):hover { color: var(--fg); }
  html body .nav button { color: var(--muted); } html body .nav button:hover { color: var(--fg); } html body .nav button.on { color: var(--accent-fg); }
  html body .linkbtn { color: var(--accent); } html body .htab .rm { color: var(--muted); } html body .htab .rm:hover { color: var(--fg); }
  html body .sp-nav button.on, html body #ap .seg button.on { background: var(--accent); color: var(--accent-fg); }
  html body .chart-seg button.on { background: color-mix(in srgb, var(--accent) 18%, transparent); color: var(--fg); }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-bottom: 18px; }
  .card { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; }
  .card .k { color: var(--muted); font-size: 12px; }
  .card .v { font-size: 22px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .card .s { color: var(--muted); font-size: 12px; }
  .card.hero { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 10%, transparent); }
  .card.hero .v { color: var(--accent); }
  .brandbar { height: 4px; border-radius: 2px; background: var(--band); margin: -4px 0 16px; opacity: .9; }
  h3 { font-size: 14px; margin: 22px 0 8px; font-weight: 600; }
  .advice { border: 1px solid var(--border); border-left: 3px solid var(--accent); border-radius: 6px;
            padding: 10px 12px; margin-bottom: 8px; }
  .advice .t { font-weight: 600; display: flex; gap: 8px; align-items: baseline; }
  .advice .t .save { margin-left: auto; color: var(--accent); white-space: nowrap; font-variant-numeric: tabular-nums; }
  .tm { color: var(--muted); font-size: .92em; white-space: nowrap; font-variant-numeric: tabular-nums; }
  .card .k .est { font-size: 10px; letter-spacing: .04em; padding: 0 5px; border-radius: 6px; border: 1px solid var(--line); color: var(--muted); margin-left: 4px; text-transform: none; }
  .advice .d { color: var(--muted); margin-top: 3px; }
  .advice ul { margin: 6px 0 0; padding-left: 18px; }
  table { border-collapse: collapse; width: 100%; }
  th, td { text-align: left; padding: 5px 8px; border-bottom: 1px solid var(--border); vertical-align: middle; }
  th { color: var(--muted); font-weight: 500; font-size: 12px; }
  td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .sw { display: inline-block; width: 12px; height: 12px; border-radius: 3px; border: 1px solid rgba(127,127,127,.5);
        vertical-align: -2px; margin-right: 6px; }
  .tag { font-size: 11px; color: var(--muted); border: 1px solid var(--border); border-radius: 10px; padding: 0 6px; margin-left: 6px; white-space: nowrap; display: inline-block; margin-top: 2px; }
  .hist { width: 100%; height: 120px; display: block; }
  .hist rect { fill: var(--accent); stroke: color-mix(in srgb, var(--fg) 35%, transparent); stroke-width: 1px; vector-effect: non-scaling-stroke; }
  .hist g.bar:hover { opacity: .75; }
  .fctl { display: flex; align-items: center; gap: 10px; margin: -2px 0 10px; color: var(--muted); font-size: 12px; }
  .fctl input[type=range] { width: 220px; accent-color: var(--accent); }
  .fctl { flex-wrap: wrap; }
  .fctl b { color: var(--fg); font-variant-numeric: tabular-nums; min-width: 38px; }
  input.cin { width: 52px; text-align: right; background: transparent; color: var(--fg); border: 1px solid var(--border); border-radius: 6px; padding: 2px 5px; font: inherit; font-size: 12px; }
  input.cin::placeholder { color: var(--muted); opacity: .8; }
  #ftable tr.okrow td { color: var(--muted); }
  .tip { position: relative; cursor: help; outline: none; }
  .tip i { display: inline-block; width: 13px; height: 13px; line-height: 13px; border-radius: 50%; border: 1px solid var(--border); font-size: 9px;
    font-style: normal; font-weight: 700; text-align: center; color: var(--muted); vertical-align: 1px; }
  .tip:hover i, .tip:focus i { border-color: var(--accent); color: var(--accent); }
  .tip::after { content: attr(data-tip); position: absolute; z-index: 20; top: calc(100% + 6px); right: 0; width: 280px; padding: 8px 10px;
    border-radius: 8px; border: 1px solid var(--border); background: linear-gradient(var(--card), var(--card)), var(--bg); color: var(--fg); font-size: 12px; font-weight: 400; line-height: 1.4;
    text-align: left; white-space: normal; box-shadow: 0 6px 20px rgba(0,0,0,.25); opacity: 0; pointer-events: none; transform: translateY(-3px);
    transition: opacity .12s, transform .12s; }
  .tip:hover::after, .tip:focus::after { opacity: 1; transform: none; }
  .fctl .tip::after, td.fpair .tip::after { right: auto; left: 0; }
  td.fpair .rowtip { margin-left: 4px; }
  .swl { display: block; white-space: nowrap; }
  .tband { display: inline-flex; width: 34px; height: 14px; border-radius: 3px; overflow: hidden; border: 1px solid var(--border); vertical-align: middle; }
  .tband i { flex: 1; }
  table.tkey { margin-top: 8px; } table.tkey td { vertical-align: middle; }
  .calsel { font: inherit; color: var(--fg); background: var(--card); border: 1px solid var(--border); border-radius: 6px; padding: 2px 4px; }
  .calst { font-size: 11px; padding: 0 7px; border-radius: 10px; border: 1px solid var(--border); color: var(--muted); white-space: nowrap; }
  .calst.ok { color: var(--ok); border-color: var(--ok); } .calst.run { color: var(--accent); border-color: var(--accent); }
  #v-cal td button { padding: 2px 8px; font-size: 12px; }
  #ftable tr:hover, #ftable tr:focus-within, .fctl:hover, .fctl:focus-within { position: relative; z-index: 5; }
  .fsum { display: flex; flex-wrap: wrap; gap: 6px 28px; border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; margin-bottom: 10px; background: var(--card); font-size: 13px; }
  .fsum .k { color: var(--muted); font-size: 12px; margin-right: 6px; }
  .fsum b { font-variant-numeric: tabular-nums; }
  .fsum .fper { margin-left: auto; color: var(--muted); font-size: 12px; cursor: pointer; }
  .tlist { margin: 4px 0 12px; padding-left: 18px; color: var(--muted); font-size: 12px; line-height: 1.5; }
  #ftable .pill { display: block; width: max-content; margin: 3px 0 0 auto; font-size: 11px; padding: 0 7px; border-radius: 10px; border: 1px solid var(--border); color: var(--muted); }
  #ftable .pill.warn { color: var(--warn); border-color: color-mix(in srgb, var(--warn) 50%, transparent); }
  #ftable .pill.ok { color: var(--ok); border-color: color-mix(in srgb, var(--ok) 50%, transparent); margin-top: 0; }
  #ftable .sub { display: block; color: var(--muted); font-size: 11px; margin-top: 2px; }
  #ftable .muted { color: var(--muted); }
  .ctab td { vertical-align: middle; }
  .hchart { width: 100%; height: auto; max-height: 240px; display: block; margin: 2px 0 6px; overflow: visible; }
  .hchart .ax { stroke: var(--border); stroke-width: 1; }
  .hchart text { fill: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; }
  .hchart .ln { fill: none; stroke: var(--accent); stroke-width: 2; stroke-linejoin: round; }
  .hchart .ar { fill: var(--accent); opacity: .14; }
  .hchart circle { fill: var(--accent); stroke: var(--card, var(--bg)); stroke-width: 2; }
  .htab td.n, .htab th.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .htab .neg { color: var(--warn, #d9822b); }
  .htab .rm { border: 0; padding: 0 4px; color: var(--muted); font-size: 15px; line-height: 1; }
  .htab .rm:hover { color: var(--fg); }
  .ttab td, .ttab th { vertical-align: middle; }
  .ttab td.n, .ttab th.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
  .ttab input { width: 74px; text-align: right; background: transparent; color: var(--fg); border: 1px solid var(--border); border-radius: 6px; padding: 3px 6px; font: inherit; }
  .ttab .using { color: var(--accent); font-weight: 600; }
  .ttab .src { display: block; color: var(--muted); font-size: 11px; }
  .hacts { display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0 6px; align-items: center; }
  .hacts .sure { border-color: var(--warn, #d9822b); color: var(--warn, #d9822b); }
  .ctab input.pr { width: 84px; text-align: right; background: transparent; color: var(--fg); border: 1px solid var(--border); border-radius: 6px; padding: 3px 6px; font: inherit; }
  .ctab select { max-width: 230px; border: 1px solid var(--border); border-radius: 6px; padding: 3px 6px; font: inherit; font-size: 12px; }
  .ctab .src { display: block; color: var(--muted); font-size: 11px; margin-top: 2px; }
  label.chk { display: flex; gap: 6px; align-items: center; }
  .cbar { display: flex; height: 10px; border-radius: 5px; overflow: hidden; margin: 2px 0 16px; background: color-mix(in srgb, var(--fg) 6%, transparent); }
  .cbar { border: 1px solid var(--border); }
  .cbar i { display: block; height: 100%; box-shadow: inset -1px 0 0 color-mix(in srgb, var(--fg) 25%, transparent); }
  .chart-seg { display: inline-flex; border: 1px solid var(--border); border-radius: 7px; overflow: hidden; margin: 0 0 10px; }
  .chart-seg button { border: 0; border-radius: 0; padding: 4px 12px; font-size: 12px; color: var(--muted); }
  .chart-seg button + button { border-left: 1px solid var(--border); }
  .chart-seg button.on { background: color-mix(in srgb, var(--accent) 18%, transparent); color: var(--fg); }
  .chart { display: none; } .chart.on { display: block; animation: v-in-r .3s cubic-bezier(.2,.7,.2,1) both; }
  .tl { display: grid; grid-template-columns: minmax(140px, 220px) 1fr; gap: 5px 12px; align-items: center; }
  .tl .lab { font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tl svg { width: 100%; height: 14px; display: block; border-radius: 3px; background: color-mix(in srgb, var(--fg) 5%, transparent); }
  .tl svg rect.run { stroke: color-mix(in srgb, var(--fg) 35%, transparent); stroke-width: 1px; vector-effect: non-scaling-stroke; }
  .tl svg.chg rect { fill: var(--fg); }
  .tl.tlw { display: grid; grid-template-columns: minmax(140px, 220px) 1fr; column-gap: 12px; }
  .tl.tlw { align-items: start; gap: 0 12px; }
  .tlw .labs { display: grid; gap: 5px; align-content: start; }
  .tlw .labs .lab { height: 14px; line-height: 14px; }
  .tlw .lanes { position: relative; display: grid; gap: 5px; align-content: start; cursor: ew-resize; touch-action: none; outline: none; padding-bottom: 2px; }
  .tlw .lanes:focus-visible { box-shadow: 0 0 0 2px color-mix(in srgb, var(--accent) 45%, transparent); border-radius: 4px; }
  .tlw .cur { position: absolute; top: -4px; bottom: 16px; width: 2px; margin-left: -1px; background: var(--accent); pointer-events: none;
    box-shadow: 0 0 0 1px color-mix(in srgb, var(--bg) 70%, transparent); transition: left .08s linear; }
  .tlw .cur::before { content: ""; position: absolute; top: -5px; left: -4px; width: 10px; height: 10px; border-radius: 50%; background: var(--accent); }
  .tlw.drag .cur { transition: none; }
  .tlro { margin-top: 10px; border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; font-size: 13px; display: flex; flex-wrap: wrap; gap: 4px 18px; align-items: baseline; background: var(--card); }
  .tlro b { font-variant-numeric: tabular-nums; }
  .tlro .k { color: var(--muted); font-size: 12px; margin-right: 4px; }
  .tlro .tc { display: inline-flex; align-items: center; gap: 4px; margin-right: 10px; white-space: nowrap; line-height: 1; }
  .tlro .tc .tc { margin-right: 2px; } .tlro .tc .sw { margin: 0; } .tlro > span { display: inline-flex; align-items: center; flex-wrap: wrap; gap: 0 5px; }
  .tl .zax { display: flex; justify-content: space-between; color: var(--muted); font-size: 11px; }
  .chart.on .tl svg { animation: wipe .7s cubic-bezier(.2,.7,.2,1) both; animation-delay: calc(var(--i, 0) * 50ms); }
  @keyframes wipe { from { clip-path: inset(0 100% 0 0); } to { clip-path: inset(0 0 0 0); } }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 8px; font-size: 12px; color: var(--muted); }
  .legend span { display: inline-flex; align-items: center; }
  .axis { color: var(--muted); font-size: 11px; display: flex; justify-content: space-between; }
  .empty { color: var(--muted); padding: 40px 0; text-align: center; }
  .note { color: var(--muted); font-size: 12px; margin-top: 18px; }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  .chip { font-size: 12px; border: 1px solid var(--border); border-radius: 12px; padding: 2px 10px; color: var(--muted);
          cursor: pointer; white-space: nowrap; }
  .chip .dot { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--muted); margin-right: 6px; }
  .chip.live .dot { background: var(--ok); } .chip.bad .dot { background: var(--warn); }
  .slots { display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0 10px; }
  .slot { border: 1px solid var(--border); border-radius: 8px; padding: 6px 9px; min-width: 92px; font-size: 12px; }
  .slot .sid { color: var(--muted); font-size: 11px; }
  .slot.empty { opacity: .5; }
  .st-ok { color: var(--ok); } .st-warn { color: var(--warn); }
  form.link { display: grid; grid-template-columns: max-content minmax(0, 320px); gap: 6px 10px; align-items: center; margin-top: 8px; }
  form.link input, form.link select { background: transparent; color: var(--fg); border: 1px solid var(--border);
          border-radius: 6px; padding: 4px 8px; font: inherit; }
  form.link .row-btn { grid-column: 2; display: flex; gap: 8px; }
  #psetup { margin-top: 14px; }
  @media (max-width: 860px) { .two { grid-template-columns: 1fr; } }

  html, body { background: var(--bg); }
  .card, .advice, .f, .pill, .deep { background: var(--card); }
  #ap-btn { padding: 5px 8px; line-height: 0; }
  #ap-btn svg { width: 16px; height: 16px; }
  #sp { display: none; border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px 14px; margin-bottom: 16px;
        background: color-mix(in srgb, var(--fg) 4%, var(--bg)); }
  #sp.on { display: block; animation: v-in-r .25s cubic-bezier(.2,.7,.2,1) both; }
  .sp-top { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
  .sp-top .grow { flex: 1; }
  .sp-nav { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
  .sp-nav button { border: 0; border-radius: 0; padding: 5px 14px; color: var(--muted); }
  .sp-nav button + button { border-left: 1px solid var(--border); }
  .sp-nav button.on { background: var(--accent); color: var(--accent-fg); }
  .sp-pane { display: none; } .sp-pane.on { display: block; animation: v-in-r .25s cubic-bezier(.2,.7,.2,1) both; }
  #ap-btn { position: relative; }
  .sp-nav .ndot, #ap-btn .ndot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-left: 7px; vertical-align: 1px; background: var(--muted); }
  .sp-nav .ndot.live { background: var(--ok); } .sp-nav .ndot.bad, #ap-btn .ndot.bad { background: var(--warn); }
  .sp-nav .ndot[hidden], #ap-btn .ndot[hidden] { display: none; }
  #ap-btn .gdot { position: absolute; top: -3px; right: -3px; margin: 0; width: 9px; height: 9px; box-shadow: 0 0 0 2px var(--bg); }
  .linkbtn { border: 0; padding: 0; color: var(--accent); text-decoration: underline; text-underline-offset: 2px; background: none; font: inherit; }
  .advice.warnbox { border-left-color: var(--warn); }
  .advice .go button + button { margin-left: 6px; }
  #ap h4, #psetup h4 { margin: 0 0 8px; font-size: 12px; font-weight: 600; color: var(--muted); text-transform: uppercase; letter-spacing: .06em; }
  #ap .row { margin-bottom: 14px; }
  #ap .pair { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; } #ap .pair .note { margin: 0; }
  #ap .th-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
  #ap .th { border: 1px solid var(--border); border-radius: 10px; padding: 7px; cursor: pointer; background: var(--bg); }
  #ap .th.on { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
  #ap .th-m { height: 54px; border-radius: 7px; border: 1px solid rgba(127,127,127,.3); padding: 7px; box-sizing: border-box; }
  #ap .th-m i { display: block; height: 7px; border-radius: 4px; margin-bottom: 6px; }
  #ap .th-n { font-weight: 600; margin-top: 6px; } #ap .th-s { color: var(--muted); font-size: 11px; }
  #ap .seg { display: inline-flex; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; flex-wrap: wrap; }
  #ap .seg button { border: 0; border-radius: 0; border-right: 1px solid var(--border); padding: 6px 14px; display: inline-flex; align-items: center; gap: 7px; }
  #ap .seg button:last-child { border-right: 0; }
  #ap .seg button.on { background: var(--accent); color: var(--accent-fg); }
  #ap .seg button i { box-shadow: 0 0 0 1.5px #fff; width: 11px; height: 11px; border-radius: 50%; display: inline-block; border: 1px solid rgba(127,127,127,.5); }
  #ap .cols { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
  #ap .cols label { display: flex; align-items: center; gap: 8px; border: 1px solid var(--border); border-radius: 8px; padding: 5px 8px; background: var(--bg); }
  #ap .cols input { width: 30px; height: 26px; padding: 0; border: 0; background: none; }
  #ap select { background: var(--bg); color: var(--fg); border: 1px solid var(--border); border-radius: 6px; padding: 5px 8px; font: inherit; }
  #ap .acts { display: flex; gap: 8px; align-items: center; }
  #ap .acts .grow { flex: 1; } #ap .acts .hint { color: var(--muted); font-size: 12px; }
  #ap .acts .save { background: var(--accent); color: var(--accent-fg); border-color: var(--accent); }
  html.apf * { font-family: var(--apf) !important; }
  /* Navigation: a segmented bar with a highlight that glides between tabs, views that slide in */
  .nav { position: relative; display: inline-flex; border: 1px solid var(--border); border-radius: 9px; padding: 3px;
         margin: 0 0 16px; gap: 2px; background: color-mix(in srgb, var(--fg) 3%, var(--bg)); max-width: 100%; overflow-x: auto; }
  .nav button { position: relative; z-index: 1; border: 0; background: transparent; padding: 6px 16px; border-radius: 6px;
                font-weight: 600; color: var(--muted); white-space: nowrap; transition: color .2s; }
  .nav button:hover { color: var(--fg); border: 0; }
  .nav button.on { color: var(--accent-fg); }
  .nav .ind { position: absolute; z-index: 0; top: 3px; bottom: 3px; left: 0; width: 0; border-radius: 6px; background: var(--accent);
              transition: left .32s cubic-bezier(.3,.7,.2,1), width .32s cubic-bezier(.3,.7,.2,1); }
  .nav .badge { display: inline-block; min-width: 16px; padding: 0 5px; margin-left: 6px; border-radius: 8px; font-size: 11px; line-height: 16px;
                background: color-mix(in srgb, var(--accent) 22%, transparent); color: inherit; }
  .nav button.on .badge { background: rgba(255,255,255,.25); }
  .nav .badge[hidden] { display: none; }
  .nav .ndot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-left: 7px; vertical-align: 1px; }
  .nav .ndot.live { background: var(--ok); } .nav .ndot.bad { background: var(--warn); }
  .view { display: none; }
  .view.on { display: block; }
  .view.in-r { animation: v-in-r .34s cubic-bezier(.2,.7,.2,1) both; }
  .view.in-l { animation: v-in-l .34s cubic-bezier(.2,.7,.2,1) both; }
  @keyframes v-in-r { from { opacity: 0; transform: translateX(18px); } }
  @keyframes v-in-l { from { opacity: 0; transform: translateX(-18px); } }
  .view.in-r .st, .view.in-l .st { animation: st-up .38s cubic-bezier(.2,.7,.2,1) both; animation-delay: calc(var(--i, 0) * 35ms + 60ms); }
  @keyframes st-up { from { opacity: 0; transform: translateY(8px); } }
  .view.in-r .hist g.bar, .view.in-l .hist g.bar { transform-box: fill-box; transform-origin: bottom; animation: bar-up .5s cubic-bezier(.2,.7,.2,1) both;
                                              animation-delay: calc(var(--i, 0) * 12ms + 80ms); }
  @keyframes bar-up { from { transform: scaleY(0); } }
  .fold .t { cursor: pointer; user-select: none; }
  .fold .t .chev { color: var(--muted); transition: transform .25s; display: inline-block; margin-right: 6px; }
  .fold.open .t .chev { transform: rotate(90deg); }
  .fold .body { display: grid; grid-template-rows: 0fr; transition: grid-template-rows .3s cubic-bezier(.2,.7,.2,1), opacity .3s; opacity: 0; }
  .fold.open .body { grid-template-rows: 1fr; opacity: 1; }
  .fold .body > div { overflow: hidden; }
  .fold .go { margin-top: 8px; }
  @media (prefers-reduced-motion: reduce) {
    #sp.on, .sp-pane.on { animation: none !important; }
    .nav .ind, .fold .body, .fold .t .chev { transition: none; }
    .view.in-r, .view.in-l, .view .st, .view .hist g.bar, .chart, .chart .tl svg { animation: none !important; }
  }
  @media (max-width: 760px) { #ap .th-grid, #ap .cols { grid-template-columns: repeat(2, minmax(0, 1fr)); } }

  /* Native dropdowns: give the list an opaque, theme-matched background so options stay readable
     (WebView2 otherwise draws a white list with the page's light text on it). */
  select, select option, select optgroup { background-color: var(--bg); color: var(--fg); }
  select option:checked { background-color: var(--accent); color: var(--accent-fg); }
</style></head>
<body><div class="wrap">
<header>
  <img class="logo" src="__LOGO__" alt="">
  <h2>Purgatory</h2>
  <span class="sub" id="sub">Waiting for a slice…</span>
  <span class="grow"></span>
  <span class="chip" id="pchip" title="Printer link" style="display:none"><span class="dot"></span><span id="pchip-t"></span></span>
  <button id="refresh" title="Analyse the last slice again">Re-analyse</button>
  <button id="ap-btn" title="Settings: printer link, timings, appearance and costs"><span class="ndot gdot" id="nb-gear" hidden></span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg></button>
</header>
<div class="brandbar"></div>
<div id="sp" role="dialog" aria-label="Settings">
  <div class="sp-top"><nav class="sp-nav" id="sp-nav"><button data-s="printer" class="on">Printer<span class="ndot" id="nb-printer" hidden></span></button><button data-s="timings">Timings</button><button data-s="appearance">Appearance</button></nav>
    <span class="grow"></span><button type="button" id="sp-close" title="Close settings">Close</button></div>
  <div class="sp-pane on" data-s="printer" id="printer">
  <div id="pbody" class="note" style="margin-top:0">Optional: check your AMS or MMU matches the slice.</div>
  <div id="psetup"><h4>Link settings</h4>
    <form class="link" id="pform" autocomplete="off">
      <label for="pkind">Printer</label>
      <select id="pkind"><option value="off">Off</option><option value="bambu">Bambu Lab (LAN mode)</option>
        <option value="klipper">Klipper (Moonraker)</option><option value="octoprint">OctoPrint</option></select>
      <label for="phost">Address</label><input id="phost" placeholder="192.168.1.50">
      <label for="pserial" class="bb">Serial number</label><input id="pserial" class="bb" placeholder="Optional, read from the printer">
      <label for="pcode" id="pcode-l">Access code</label><input id="pcode" type="password">
      <div class="row-btn"><button type="submit">Save and connect</button><button type="button" id="poff">Turn off</button></div>
    </form>
    <div class="note" id="phelp"></div>
    <div class="note">Read only. Purgatory never sends commands to your printer.</div>
  </div>
  </div>
  <div class="sp-pane" data-s="timings"><div id="tbody"><div class="note" style="margin-top:0">Slice a plate to set timings for its printer.</div></div></div>
  <div class="sp-pane" data-s="appearance"><div id="ap"></div>
  </div>
</div>
<nav class="nav" id="nav" role="tablist">
  <span class="ind" id="nav-ind"></span>
  <button data-v="overview" role="tab">Overview</button>
  <button data-v="flush" role="tab">Flush Values<span class="badge" id="nb-flush" hidden></span></button>
  <button data-v="calibrate" role="tab">Calibrate<span class="badge" id="nb-cal" hidden></span></button>
  <button data-v="changes" role="tab">Colour Changes</button>
  <button data-v="filaments" role="tab">Filaments</button>
  <button data-v="costs" role="tab">Costs</button>
  <button data-v="history" role="tab">History</button>
</nav>
<section class="view" data-v="overview"><div id="out"><div class="empty">Slice a plate with more than one filament to see where the purge goes.</div></div></section>
<section class="view" data-v="flush" id="v-flush"><div class="empty">Slice a plate first.</div></section>
<section class="view" data-v="calibrate"><div id="v-cal"><div class="empty">Slice a plate first.</div></div></section>
<section class="view" data-v="changes" id="v-changes"><div class="empty">Slice a plate first.</div></section>
<section class="view" data-v="filaments" id="v-filaments"><div class="empty">Slice a plate first.</div></section>
<section class="view" data-v="costs">
  <div id="v-costs"><div class="empty">Slice a plate first.</div></div>
  <div class="note" style="margin-top:14px">Currency is in <button type="button" class="linkbtn" data-settings="costs">Settings ▸ Appearance</button>.</div>
</section>
<section class="view" data-v="history"><div id="v-history"><div class="empty">No savings recorded yet.</div></div></section>
</div>
<script>
(function () {
  // Appearance. Default = Orca's light or dark colours with Purgatory's accent; Orca theme = Orca's own accent too.
  var saved = __LOOK__, cur = JSON.parse(JSON.stringify(saved));
  var BRAND = "#7E86F0", FONTS = {"def": "", "sans": "Arial, Helvetica, \"Liberation Sans\", \"Nimbus Sans\", sans-serif", "wide": "Verdana, \"DejaVu Sans\", \"Bitstream Vera Sans\", sans-serif", "serif": "Georgia, \"Times New Roman\", \"DejaVu Serif\", \"Liberation Serif\", serif", "mono": "Consolas, Menlo, \"DejaVu Sans Mono\", \"Liberation Mono\", monospace"};
  var CCY = [["GBP", "£ GBP"], ["EUR", "€ EUR"], ["USD", "$ USD"], ["AUD", "A$ AUD"], ["CAD", "C$ CAD"], ["NZD", "NZ$ NZD"], ["CHF", "CHF"], ["SEK", "kr SEK"],
    ["NOK", "kr NOK"], ["DKK", "kr DKK"], ["PLN", "zł PLN"], ["JPY", "¥ JPY"], ["CNY", "¥ CNY"], ["INR", "₹ INR"]];
  var KEYS = [["accent", "Accent"], ["bg", "Background"], ["card", "Cards"], ["border", "Borders"], ["fg", "Text"], ["muted", "Muted text"]];
  var root = document.documentElement, box = document.getElementById("ap");
  function lum(h) { h = h.replace("#", ""); return (0.2126 * parseInt(h.substr(0, 2), 16) + 0.7152 * parseInt(h.substr(2, 2), 16) + 0.0722 * parseInt(h.substr(4, 2), 16)) / 255; }
  function apply(a) {
    ["bg", "fg", "muted", "border", "card", "accent", "accent-fg"].forEach(function (k) { root.style.removeProperty("--" + k); });
    var p = a.theme === "custom" ? a.custom : null;
    if (p) ["bg", "card", "border", "fg", "muted"].forEach(function (k) { root.style.setProperty("--" + k, p[k]); });
    var acc = a.theme === "custom" ? a.custom.accent : (a.theme === "default" ? BRAND : null);
    if (acc) { root.style.setProperty("--accent", acc); root.style.setProperty("--accent-fg", lum(acc) > 0.62 ? "#111" : "#fff"); }
    else { root.style.setProperty("--accent", "var(--orca-accent, #009688)"); root.style.setProperty("--accent-fg", "var(--orca-accent-fg, #fff)"); }
    root.style.setProperty("--apf", FONTS[a.font] || "");
    root.classList.toggle("apf", !!FONTS[a.font]);
    root.style.zoom = a.size === 100 ? "" : a.size / 100;
  }
  function thumb(t) {
    var p = t === "custom" ? cur.custom : null;
    var bg = p ? p.bg : "linear-gradient(135deg, #f3f4f6 50%, #2b2b2e 50%)", c = p ? p.card : "rgba(127,127,127,.35)";
    var acc = t === "custom" ? cur.custom.accent : (t === "default" ? BRAND : "var(--orca-accent, #009688)");
    return '<div class="th-m" style="background:' + bg + '"><i style="background:' + acc + ';width:40%"></i><i style="background:' + c + '"></i><i style="background:' + c + ';width:70%"></i></div>';
  }
  function seg(name, opts, val) {
    return '<div class="seg" data-seg="' + name + '">' + opts.map(function (o) {
      return '<button data-v="' + o[0] + '" class="' + (String(val) === String(o[0]) ? "on" : "") + '">' + (o[2] ? '<i style="background:' + o[2] + '"></i>' : "") + o[1] + "</button>";
    }).join("") + "</div>";
  }
  function draw() {
    var th = [["default", "Default", "Purgatory default palette"], ["orca", "Orca theme", "Follows OrcaSlicer's theme"], ["custom", "Custom", "Your own colours"]];
    var h = '<div class="row"><h4>Theme</h4><div class="th-grid">' + th.map(function (t) {
      return '<div class="th' + (cur.theme === t[0] ? " on" : "") + '" data-th="' + t[0] + '">' + thumb(t[0]) + '<div class="th-n">' + t[1] + '</div><div class="th-s">' + t[2] + "</div></div>";
    }).join("") + "</div></div>";
    if (cur.theme === "custom") {
      h += '<div class="row"><h4>Custom colours</h4><div class="cols">' + KEYS.map(function (k) {
        return '<label><input type="color" data-c="' + k[0] + '" value="' + cur.custom[k[0]] + '">' + k[1] + "</label>";
      }).join("") + "</div></div>";
    }
    h += '<div class="row"><h4>Text</h4><div class="pair"><select id="ap-font" aria-label="Font">' + [["def", "Default (OrcaSlicer's)"], ["sans", "Classic Sans"], ["wide", "Easy Read"], ["serif", "Serif"], ["mono", "Monospace"]].map(function (f) {
      return '<option value="' + f[0] + '"' + (cur.font === f[0] ? " selected" : "") + ">" + f[1] + "</option>";
    }).join("") + "</select>" + seg("size", [[90, "Small"], [100, "Default"], [110, "Large"], [120, "Extra large"]], cur.size) + "</div></div>";
    h += '<div class="row" id="ap-costs"><h4>Currency</h4><div class="pair"><select id="ap-ccur" aria-label="Currency">' + CCY.map(function (c) {
      return '<option value="' + c[0] + '"' + (window.purgCcy === c[0] ? " selected" : "") + ">" + c[1] + "</option>";
    }).join("") + '</select><div class="note">Currency only changes the symbol. Prices come from your filament profiles.</div></div></div>';
    h += '<div class="acts"><button id="ap-reset">Reset</button><span class="hint">Changes show as you pick. Only this tab changes.</span><span class="grow"></span>' +
      '<button id="ap-cancel">Cancel</button><button class="save" id="ap-save">Save</button></div>';
    box.innerHTML = h;
  }
  function change() { apply(cur); draw(); }
  box.addEventListener("click", function (e) {
    var t = e.target.closest("[data-th], [data-seg] button, #ap-reset, #ap-cancel, #ap-save");
    if (!t) return;
    if (t.dataset.th) cur.theme = t.dataset.th;
    else if (t.parentNode.dataset && t.parentNode.dataset.seg) { var k = t.parentNode.dataset.seg; cur[k] = k === "size" ? +t.dataset.v : t.dataset.v; }
    else if (t.id === "ap-reset") cur = { theme: "default", font: "def", size: 100, custom: cur.custom };
    else if (t.id === "ap-cancel") { cur = JSON.parse(JSON.stringify(saved)); apply(cur); window.purgSettings(null); return; }
    else if (t.id === "ap-save") {
      saved = JSON.parse(JSON.stringify(cur)); orca.postMessage({ type: "look_save", look: saved });
      var cc = document.getElementById("ap-ccur");
      if (cc && cc.value !== window.purgCcy) { window.purgCcy = cc.value; orca.postMessage({ type: "costs", act: "settings", currency: cc.value }); }
      window.purgSettings(null); return;
    }
    change();
  });
  box.addEventListener("input", function (e) {
    if (e.target.dataset.c) { cur.custom[e.target.dataset.c] = e.target.value; apply(cur); }
    if (e.target.id === "ap-font") { cur.font = e.target.value; apply(cur); }
    if (e.target.id === "ap-ccur") e.target.dataset.touched = "1";
  });
  // The settings panel: Printer (link), Timings and Appearance (with Costs). purgSettings(section) opens it, (null) closes it.
  var sp = document.getElementById("sp");
  function section(name) {
    Array.prototype.forEach.call(sp.querySelectorAll(".sp-nav button"), function (b) { b.classList.toggle("on", b.dataset.s === name); });
    Array.prototype.forEach.call(sp.querySelectorAll(".sp-pane"), function (p) { p.classList.toggle("on", p.dataset.s === name); });
    try { localStorage.setItem("purgatory.settings", name); } catch (e) {}
  }
  window.purgSettings = function (name) {
    if (name === null) {
      if (sp.classList.contains("on")) { cur = JSON.parse(JSON.stringify(saved)); apply(cur); }
      sp.classList.remove("on"); return;
    }
    if (!name) { try { name = localStorage.getItem("purgatory.settings"); } catch (e) {} }
    var costs = name === "costs" || name === "prices";
    if (costs) name = "appearance";
    if (["printer", "timings", "appearance"].indexOf(name) < 0) name = "printer";
    draw(); section(name); sp.classList.add("on");
    var el = costs ? document.getElementById("ap-costs") : sp;
    if (el.scrollIntoView) el.scrollIntoView({ block: costs ? "center" : "nearest" });
  };
  sp.querySelector(".sp-nav").addEventListener("click", function (e) { var b = e.target.closest("button"); if (b) section(b.dataset.s); });
  document.getElementById("sp-close").addEventListener("click", function () { window.purgSettings(null); });
  document.getElementById("ap-btn").addEventListener("click", function () {
    window.purgSettings(sp.classList.contains("on") ? null : undefined);
  });
  document.addEventListener("click", function (e) {
    var t = e.target.closest("[data-settings]"); if (t) window.purgSettings(t.getAttribute("data-settings"));
  });
  apply(cur);
})();
</script>
<script>
(function () {
  var out = document.getElementById("out"), sub = document.getElementById("sub");
  function esc(v) { var d = document.createElement("span"); d.textContent = v == null ? "" : String(v); return d.innerHTML; }
  function g(v) { return v == null ? "–" : (v >= 100 ? v.toFixed(0) : v.toFixed(1)) + " g"; }
  // Durations are estimates, so round them the way a person would say them.
  function hm(sec) {
    if (sec == null || !isFinite(sec)) return "–";
    var a = Math.abs(Math.round(sec));
    if (a < 60) return a + " s";
    if (a < 3600) return Math.round(a / 60) + " min";
    var h = Math.floor(a / 3600), m = Math.round((a % 3600) / 60);
    if (m === 60) { h++; m = 0; }
    return h + " h" + (m ? " " + m + " min" : "");
  }
  function tsave(sec) { return sec > 0 ? "≈ −" + hm(sec) : sec < 0 ? "≈ +" + hm(-sec) : ""; }
  function srcLabel(x) {
    if (!x) return "assumed";
    if (x === "profile") return "printer profile";
    if (x === "you") return "your value";
    if (x === "assumed") return "assumed";
    var m = /^measured ×(\d+)/.exec(x);
    return m ? "measured over " + m[1] + " changes" : x;
  }
  function timeBasis(t) {
    if (!t) return "";
    var src = t.src || {}, bits = [];
    bits.push(t.load_s + " s load (" + srcLabel(src.load) + ") + " + t.unload_s + " s unload (" + srcLabel(src.unload) + ") per filament swap");
    if (t.switch_s) bits.push(t.switch_s + " s per nozzle switch (" + srcLabel(src.switch) + ")");
    if (t.hotend_s) bits.push(t.hotend_s + " s per hotend change (" + srcLabel(src.hotend) + ")");
    bits.push("flushing at " + t.flush_speed + " mm³/s (" + srcLabel(src.flush_speed) + ")");
    return "Rough estimates: " + bits.join(", ") + ".";
  }
  function sw(f) { return '<span class="sw" style="background:' + esc(f.colour) + '"></span>'; }
  function fname(f) { return sw(f) + esc(f.index + ". " + f.name); }
  function swap(a, b) { return '<span class="swl">' + a + ' <span class="muted">→</span></span><span class="swl">' + b + "</span>"; }
  function hist(h, fils) {
    // One bar per band of layers, stacked by the filament each change switched into.
    var fmap = {}; (fils || []).forEach(function (f) { fmap[f.index] = f; });
    var max = 1, used = {}; h.forEach(function (b) { if (b.changes > max) max = b.changes; });
    var w = 1000, ht = 120, bw = w / h.length, bars = "";
    h.forEach(function (b, i) {
      if (!b.changes) return;
      var z = (b.z_lo != null ? b.z_lo.toFixed(2) : "?") + "–" + (b.z_hi != null ? b.z_hi.toFixed(2) : "?") + " mm";
      var unit = (ht - 4) / max, y = ht, segs = "", tip = [];
      var by = b.by && b.by.length ? b.by : [[0, b.changes]];
      by.forEach(function (p) {
        var f = fmap[p[0]], hh = Math.max(1.5, unit * p[1]);
        y -= hh; used[p[0]] = true;
        segs += '<rect x="' + (i * bw + 1).toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + Math.max(1, bw - 2).toFixed(1) +
          '" height="' + hh.toFixed(1) + '"' + (f ? ' style="fill:' + esc(f.colour) + '"' : "") + "></rect>";
        tip.push((f ? f.index + ". " + f.name : "Other") + ": " + p[1]);
      });
      bars += '<g class="bar" style="--i:' + i + '"><title>Layers ' + b.from + "–" + b.to + " (Z " + z + "): " + b.changes +
        " change" + (b.changes === 1 ? "" : "s") + "\n" + esc(tip.join("\n")) + "</title>" + segs + "</g>";
    });
    var first = h[0], last = h[h.length - 1];
    var legend = (fils || []).filter(function (f) { return used[f.index]; }).map(function (f) {
      return "<span>" + sw(f) + esc(f.index + ". " + f.name) + "</span>";
    }).join("");
    return '<svg class="hist" viewBox="0 0 ' + w + " " + ht + '" preserveAspectRatio="none">' +
      bars + "</svg>" +
      '<div class="axis"><span>Layer ' + first.from + (first.z_lo != null ? " · Z " + first.z_lo.toFixed(1) : "") +
      "</span><span>Layer " + last.to + (last.z_hi != null ? " · Z " + last.z_hi.toFixed(1) + " mm" : "") + "</span></div>" +
      (legend ? '<div class="legend"><span>Bars show the filament each change switched to:</span>' + legend + "</div>" : "");
  }
  // ---- navigation
  var ORDER = ["overview", "flush", "calibrate", "changes", "filaments", "costs", "history"], current = null;
  function $(id) { return document.getElementById(id); }
  function stagger(root, sel) {
    Array.prototype.forEach.call(root.querySelectorAll(sel), function (el, i) { if (i < 24) { el.classList.add("st"); el.style.setProperty("--i", i); } });
  }
  function moveInd() {
    var on = document.querySelector('.nav button.on'), ind = $("nav-ind");
    if (on) { ind.style.left = on.offsetLeft + "px"; ind.style.width = on.offsetWidth + "px"; }
  }
  function show(v, quiet) {
    if (ORDER.indexOf(v) < 0) v = "overview";
    var dir = current && ORDER.indexOf(v) < ORDER.indexOf(current) ? "in-l" : "in-r";
    Array.prototype.forEach.call(document.querySelectorAll(".nav button"), function (b) {
      var on = b.getAttribute("data-v") === v; b.classList.toggle("on", on); b.setAttribute("aria-selected", on ? "true" : "false");
    });
    Array.prototype.forEach.call(document.querySelectorAll(".view"), function (el) {
      el.classList.remove("on", "in-r", "in-l");
      if (el.getAttribute("data-v") === v) { el.classList.add("on"); if (!quiet) { void el.offsetWidth; el.classList.add(dir); } }
    });
    current = v; moveInd();
    try { localStorage.setItem("purgatory.view", v); } catch (e) {}
  }
  function replay() {  // re-run the entrance of the open view after new data arrives
    var el = document.querySelector(".view.on");
    if (el) { el.classList.remove("in-r", "in-l"); void el.offsetWidth; el.classList.add("in-r"); }
  }
  Array.prototype.forEach.call(document.querySelectorAll(".nav button"), function (b) {
    b.addEventListener("click", function () { if (b.getAttribute("data-v") !== current) show(b.getAttribute("data-v")); });
  });
  $("nav").addEventListener("keydown", function (e) {
    var i = ORDER.indexOf(current);
    if (e.key === "ArrowRight") show(ORDER[Math.min(ORDER.length - 1, i + 1)]);
    else if (e.key === "ArrowLeft") show(ORDER[Math.max(0, i - 1)]);
  });
  window.addEventListener("resize", moveInd);
  var first = "overview";
  try { first = localStorage.getItem("purgatory.view") || "overview"; } catch (e) {}
  show(first, true);

  function timeline(t, fils) {
    if (!t || !t.lanes || !t.lanes.length) return '<div class="note">No layer data in this G-code.</div>';
    var fmap = {}; (fils || []).forEach(function (f) { fmap[f.index] = f; });
    var W = 1000, n = t.bins, bw = W / n, labs = "", lanes = "";
    t.lanes.forEach(function (ln, i) {
      var f = fmap[ln.f] || { index: ln.f, name: "Filament " + ln.f, colour: "#888888" };
      var runs = ln.runs.map(function (r) {
        return '<rect class="run" x="' + (r[0] * bw).toFixed(1) + '" y="1" width="' + Math.max(1.5, (r[1] - r[0] + 1) * bw).toFixed(1) +
          '" height="12" rx="2" style="fill:' + esc(f.colour) + '"></rect>';
      }).join("");
      labs += '<div class="lab">' + fname(f) + "</div>";
      lanes += '<svg viewBox="0 0 ' + W + ' 14" preserveAspectRatio="none" style="--i:' + i + '">' + runs + "</svg>";
    });
    var max = 1; t.changes.forEach(function (c) { if (c > max) max = c; });
    var ticks = t.changes.map(function (c, i) {
      return c ? '<rect x="' + (i * bw).toFixed(1) + '" y="0" width="' + Math.max(1.5, bw).toFixed(1) + '" height="14" opacity="' +
        (0.2 + 0.8 * c / max).toFixed(2) + '"></rect>' : "";
    }).join("");
    labs += '<div class="lab" style="color:var(--muted)">Colour changes</div>';
    lanes += '<svg class="chg" viewBox="0 0 ' + W + ' 14" preserveAspectRatio="none" style="--i:' + t.lanes.length + '">' + ticks + "</svg>";
    var zm = t.z_max, zl = [0, .25, .5, .75, 1].map(function (q) {
      return "<span>" + (zm != null ? "Z " + (zm * q).toFixed(0) + (q === 1 ? " mm" : "") : "Layer " + Math.round(t.layers * q)) + "</span>";
    }).join("");
    lanes += '<div class="zax">' + zl + '</div><div class="cur" id="tlcur"></div>';
    return '<div class="tl tlw" id="tlw"><div class="labs">' + labs + '</div><div class="lanes" id="tllanes" tabindex="0" role="slider" aria-label="Layer" aria-valuemin="1" aria-valuemax="' +
      t.layers + '">' + lanes + '</div></div><div class="tlro" id="tlro"></div>' +
      '<div class="note" style="margin-top:6px">Drag, or use the arrow keys, to step through layers.</div>';
  }

  function scrubber(t, fils) {
    var lanes = $("tllanes"), cur = $("tlcur"), ro = $("tlro"), wrap = $("tlw");
    if (!lanes || !t) return;
    var fmap = {}; (fils || []).forEach(function (f) { fmap[f.index] = f; });
    function chip(i) { var f = fmap[i] || { index: i, name: "Filament " + i, colour: "#888888" };
      return '<span class="tc" title="' + esc(f.name) + '">' + sw(f) + esc(i) + "</span>"; }
    var L = Math.max(0, Math.min(t.layers - 1, t.start || 0));
    function set(v) {
      L = Math.max(0, Math.min(t.layers - 1, v));
      cur.style.left = (100 * (L + 0.5) / t.layers) + "%";
      lanes.setAttribute("aria-valuenow", L + 1);
      var z = t.z && t.z[L], act = (t.act && t.act[L]) || [], ch = (t.chg && t.chg[L]) || [];
      var nch = ch.reduce(function (s, c) { return s + c[2]; }, 0);
      lanes.setAttribute("aria-valuetext", "Layer " + (L + 1) + (z != null ? ", Z " + z.toFixed(2) + " mm" : "") + ", " + nch + " changes");
      ro.innerHTML = '<span><span class="k">Layer</span><b>' + (L + 1) + "</b> of " + t.layers + "</span>" +
        (z != null ? '<span><span class="k">Z</span><b>' + z.toFixed(2) + " mm</b></span>" : "") +
        '<span><span class="k">Printing</span>' + (act.length ? act.map(chip).join("") : "nothing on this layer") + "</span>" +
        '<span><span class="k">' + (nch === 1 ? "1 change" : nch + " changes") + "</span>" +
        ch.map(function (c) { return '<span class="tc">' + (c[0] ? chip(c[0]) + "→ " : "→ ") + chip(c[1]) + (c[2] > 1 ? "×" + c[2] : "") + "</span>"; }).join("") + "</span>";
    }
    function at(e) { var r = lanes.getBoundingClientRect(); set(Math.floor((e.clientX - r.left) / r.width * t.layers)); }
    lanes.addEventListener("pointerdown", function (e) {
      lanes.focus(); wrap.classList.add("drag"); at(e);
      try { lanes.setPointerCapture(e.pointerId); } catch (x) {}
    });
    lanes.addEventListener("pointermove", function (e) { if (wrap.classList.contains("drag")) at(e); });
    ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (ev) { lanes.addEventListener(ev, function () { wrap.classList.remove("drag"); }); });
    lanes.addEventListener("keydown", function (e) {
      var step = e.shiftKey ? 10 : 1, k = e.key;
      if (k === "ArrowRight" || k === "ArrowUp") set(L + step);
      else if (k === "ArrowLeft" || k === "ArrowDown") set(L - step);
      else if (k === "PageUp") set(L + 50); else if (k === "PageDown") set(L - 50);
      else if (k === "Home") set(0); else if (k === "End") set(t.layers - 1);
      else return;
      e.preventDefault();
    });
    set(L);
  }

  // ---- Flush Values: recommendations, previewed live at any contingency
  var flushState = { margin: null, off: {}, cont: { by_step: {}, by_pair: {} }, each: false };
  try { flushState.each = localStorage.getItem("purgatory.fper") === "each"; } catch (e) {}
  function mFor(p) {
    var c = flushState.cont;
    if (c.by_pair[p.pkey] != null) return [c.by_pair[p.pkey], "pair"];
    if (p.proven != null) return [0, "proven"];
    return [0, "auto"];
  }
  function pctIn(cls, key, val, ph, title) {
    return '<input class="cin ' + cls + '" type="number" min="0" max="100" step="5" data-key="' + esc(key) + '" value="' + (val != null ? esc(val) : "") +
      '" placeholder="' + esc(ph) + '" title="' + esc(title) + '">';
  }
  function flushDecide(now, model, m, strict, nocap, st) {  // same rules as flushDecide() in the plugin
    st = st || 5;
    var target = st * Math.ceil(model * (1 + m / 100) / st - 1e-9);
    if (nocap && now - target >= Math.max(20, 0.1 * now)) return ["lower", target, false];
    if (now - target >= Math.max(20, 0.1 * now)) return ["lower", st * Math.ceil(Math.max(target, now * (1 - 0.6)) / st - 1e-9), target < now * (1 - 0.6)];
    if (strict ? target - now >= Math.max(20, 0.1 * target) : model - now >= Math.max(30, 0.15 * model)) return ["raise", target, false];
    return ["ok", now, false];
  }
  function fkey(p) { return p.extruder + "," + p.from.index + "," + p.to.index; }
  function flushRows(r) {
    var rows = [];
    (r.flush_pairs || []).forEach(function (p) {
      var need = p.proven != null ? p.proven : p.model, mm = mFor(p), d = flushDecide(p.now, need, mm[0], mm[1] !== "auto", p.proven != null, mm[1] === "pair" || mm[1] === "step" ? 1 : 5);
      var am = p.proven != null ? 0 : (p.auto_m != null ? p.auto_m : 5), rd = flushDecide(p.now, need, am, false, p.proven != null);  // Recommended ignores what the user types
      var row = { p: p, action: d[0], sug: d[1], capped: d[2], k: fkey(p), m: mm[0], msrc: mm[1], need: need, am: am, rAct: rd[0], rec: rd[1], rCap: rd[2] };
      row.cell = p.mult > 0 ? Math.ceil(row.sug / p.mult - 1e-9) : row.sug;
      row.dg = p.count * (row.sug - p.now) * p.gpm;
      rows.push(row);
    });
    return rows;
  }
  var TIP = {
    slice: "What this slice flushes now.",
    need: "Orca's own flush estimate for this swap, or your proven value once calibrated.",
    cont: "Optional extra on top of the estimate. Purgatory suggests one per swap but adds none unless you type it or click the suggestion.",
    nv: "What applying sets: estimated need plus any contingency in this row.",
    rec: "Estimated need plus Purgatory's suggested contingency. It doesn't change when you edit. ↑ more than now, ↓ less.",
    after: "What applying it changes over the whole print. Tick Show each change to see it per filament change (one per layer where the swap happens)."
  };
  function th(label, tip, cls) { return '<th class="' + (cls || "") + '"><span class="tip" tabindex="0" data-tip="' + esc(tip) + '">' + esc(label) + ' <i>?</i></span></th>'; }
  function explain(x) {  // one plain sentence per row, shown on hover
    var p = x.p, n = Math.round(p.now), need = Math.round(p.model), times = p.count ? " over its " + p.count + " swap" + (p.count === 1 ? "" : "s") : "";
    var s = p.from.index + ". " + p.from.name + " to " + p.to.index + ". " + p.to.name + ": this slice flushes " + n + " mm³ and the estimated need is about " + need + " mm³";
    if (x.action === "ok") return s + ", so the current value is fine and nothing changes.";
    var why = x.lowNow ? ", so some of the old colour may show." : x.action === "lower" ? ", so it flushes more than it needs." : ", which is under the " + x.m + "% contingency you set for it.";
    var to = (x.m ? " With " + x.m + "% contingency" : " With no contingency added") + " the new value is " + x.sug + " mm³, which " +
      (Math.abs(x.dg) < 0.05 ? "makes little difference to the total" : (x.dg < 0 ? "saves " + g(-x.dg) : "adds " + g(x.dg)) + " of flush" + times) + ".";
    return s + why + to + (p.count ? "" : " This swap isn't used in this slice.");
  }
  function flushHTML(r) {
    if (!r.flush_pairs || !r.flush_pairs.length) return '<h3 style="margin-top:0">Recommended flush values</h3><div class="note">No flush values to check in this slice.</div>';
    flushState.margin = r.flush_margin_pct;
    flushState.cont = { by_step: Object.assign({}, (r.flush_contingency || {}).by_step), by_pair: Object.assign({}, (r.flush_contingency || {}).by_pair) };
    var anyMult = r.flush_pairs.some(function (p) { return p.mult !== 1; });
    // A fixed set of rows in a steady order (most-used swaps first); recalculating only changes cells.
    var rows = flushRows(r).filter(function (x) { return x.p.count > 0 || x.action !== "ok"; });
    rows.sort(function (a, b) { return b.p.count - a.p.count || a.p.from.index - b.p.from.index || a.p.to.index - b.p.to.index; });
    flushState.keys = rows.slice(0, 60).map(function (x) { return x.k; });
    var body = rows.slice(0, 60).map(function (x) {
      var p = x.p;
      return '<tr data-k="' + esc(x.k) + '"><td><input type="checkbox" class="fpick" data-k="' + esc(x.k) + '"></td><td class="fpair">' +
        swap(fname(p.from), fname(p.to)) + (p.extruder_label ? '<span class="tag">' + esc(p.extruder_label) + "</span>" : "") +
        p.why.map(function (w) { return '<span class="tag">' + esc(w) + "</span>"; }).join("") +
        ' <span class="tip rowtip" tabindex="0" data-tip=""><i>i</i></span></td><td class="n">' + (p.count ? esc(p.count) : "–") +
        '</td><td class="n">' + Math.round(p.now) + ' mm³<span class="c-st"></span></td><td class="n">' +
        (p.proven != null ? "<b>" + Math.round(p.proven) + ' mm³</b><span class="sub">proven · Orca ' + Math.round(p.model) + "</span>" : Math.round(p.model) + " mm³") + '</td><td class="n">' +
        pctIn("cpair", p.pkey, flushState.cont.by_pair[p.pkey], "", "Contingency for this swap only") + '%<span class="sub c-src"></span></td>' +
        '<td class="n c-nv"></td><td class="n c-rec"></td>' + (anyMult ? '<td class="n c-cell"></td>' : "") + '<td class="n c-after"></td></tr>';
    }).join("");
    return '<h3 style="margin-top:0">Recommended flush values</h3>' +
      '<div class="note" style="margin:-4px 0 10px">One row per colour swap. Tick what to change, then apply. Nothing changes in Orca until you do.</div>' +
      '<div class="fsum" id="fsum"><div><span class="k">Flush in this slice</span><b id="fs-now"></b></div>' +
      '<div><span class="k">With the ticked values</span><b id="fs-after"></b> <span id="fs-d"></span></div>' +
      '<div><span class="k">Swaps that may bleed</span><b id="fs-risk"></b></div>' +
      '<label class="chk fper" title="After applying: show the change per filament change instead of over the whole print"><input type="checkbox" id="fper"' + (flushState.each ? " checked" : "") + "> Show each change</label></div>" +
      '<table id="ftable"><thead><tr><th><input type="checkbox" id="fall" title="Tick all"></th><th>Colour swap</th><th class="n">Times</th>' +
      th("This slice", TIP.slice, "n") + th("Estimated need", TIP.need, "n") + th("Contingency", TIP.cont, "n") + th("New value", TIP.nv, "n") + th("Recommended", TIP.rec, "n") +
      (anyMult ? th("Enter in table", "Orca multiplies the table by your flush multiplier. Type this number in.", "n") : "") +
      th("After applying", TIP.after, "n") + '</tr></thead><tbody id="fbody">' + body + "</tbody></table>" +
      '<div class="note" style="margin-top:4px">* Cut capped at 60% for now.</div>' +
      '<div class="advice" style="margin-top:10px"><div class="t"><span>Apply the ticked values</span></div>' +
      '<div class="d">Saves a copy of your project with these values. Your original isn\'t touched.</div>' +
      '<div style="margin-top:8px"><button id="fapply" type="button">Make a project copy with <span id="fcount">0</span> new values</button><div class="note" id="fresult" style="margin-top:6px"></div></div></div>' +
      '<div class="advice" style="margin-top:10px"><div class="t"><span>Print a flush test first</span></div>' +
      '<div class="d">Small blocks, one per ticked swap, to check for streaks first.</div>' +
      '<div style="margin-top:8px"><button id="ftest" type="button">Make a flush test with <span id="ftcount">0</span> blocks</button>' +
      '<div class="note" id="ftresult" style="margin-top:6px"></div><div id="ftkey"></div></div></div>';
  }
  function testBands(picks) {
    var seen = {}, n = 0;
    (picks || []).forEach(function (p) { var k = Math.min(p[1], p[2]) + "-" + Math.max(p[1], p[2]); if (!seen[k]) { seen[k] = 1; n++; } });
    return Math.min(n, 10);
  }
  function testKey(m, fils) {
    var fmap = {}; (fils || []).forEach(function (f) { fmap[f.index] = f; });
    function f(i) { return fmap[i] || { index: i, name: "Filament " + i, colour: "#888888" }; }
    function v(x) { return x.mm3 == null ? "–" : x.mm3 + " mm³" + (x.new ? "" : " (unchanged)"); }
    var rows = m.bands.map(function (b) {
      return '<tr><td class="n">' + b.band + '</td><td><span class="tband"><i style="background:' + esc(f(b.a).colour) + '"></i><i style="background:' + esc(f(b.b).colour) + '"></i></span></td>' +
        "<td>Left " + fname(f(b.a)) + "<br>Right " + fname(f(b.b)) + '</td><td class="n">' + b.a + " → " + b.b + ": " + v(b.ab) + "<br>" + b.b + " → " + b.a + ": " + v(b.ba) + "</td></tr>";
    }).join("");
    return '<table class="tkey"><tr><th class="n">Block</th><th></th><th>Colours</th><th class="n">Flush in the test</th></tr>' + rows + "</table>" +
      '<div class="note" style="margin-top:4px">Block 1 is front left, then left to right, row by row. Ignore the bottom layer. A tint of the other colour where they meet means that swap needs more flush.</div>';
  }
  function setHTML(el, h) { if (el && el.innerHTML !== h) el.innerHTML = h; }  // only touch what changed
  function setText(el, t) { if (el && el.textContent !== t) el.textContent = t; }
  function flushTable(r) {
    var body = $("fbody");
    if (!body) return;
    var by = {}, now = 0, after = 0, riskNow = 0, riskAfter = 0, ticked = 0, nused = 0, picks = [], anyOn = false, allOn = true;
    flushRows(r).forEach(function (x) {
      x.lowNow = x.need - x.p.now >= Math.max(30, 0.15 * x.need);
      by[x.k] = x;
      if (!x.p.count) return;
      var on = x.action !== "ok" && !flushState.off[x.k];
      now += x.p.count * x.p.now * x.p.gpm;
      after += x.p.count * (on ? x.sug : x.p.now) * x.p.gpm;
      if (x.lowNow) { riskNow++; if (!on) riskAfter++; }
    });
    (flushState.keys || []).forEach(function (k) {
      var x = by[k], tr = body.querySelector('tr[data-k="' + k + '"]');
      if (!x || !tr) return;
      var ok = x.action === "ok", on = !ok && !flushState.off[k];
      if (on) { ticked++; picks.push(k.split(",").map(Number)); }
      if (!ok) { anyOn = anyOn || on; allOn = allOn && on; if (x.p.count) nused++; }
      var cb = tr.querySelector(".fpick"); cb.checked = on; cb.disabled = ok;
      tr.classList.toggle("okrow", ok);
      setHTML(tr.querySelector(".c-st"), x.lowNow ? '<span class="pill warn">May bleed</span>' : x.action === "lower" ? '<span class="pill">More than needed</span>' :
        x.action === "raise" ? '<span class="pill">Under your contingency</span>' : '<span class="pill ok">Clean</span>');
      var inp = tr.querySelector("input.cpair");
      if (document.activeElement !== inp) { var v = flushState.cont.by_pair[x.p.pkey]; inp.value = v != null ? v : ""; }
      inp.placeholder = x.msrc === "pair" ? "" : x.m;
      setHTML(tr.querySelector(".c-src"), x.msrc === "auto" ? '<button type="button" class="linkbtn usesug" data-key="' + esc(x.p.pkey) + '" data-v="' + x.am + '" title="Use the suggested contingency">suggested ' + x.am + "%</button>" :
        x.msrc === "proven" ? "proven" : "");
      setHTML(tr.querySelector(".c-nv"), ok ? '<span class="muted">' + Math.round(x.need * (1 + x.m / 100)) + ' mm³</span><span class="sub">close enough, keeps ' + Math.round(x.p.now) + "</span>" :
        "<b>" + x.sug + " mm³</b>" + (x.capped ? " *" : ""));
      var arrow = x.rAct === "raise" ? "↑ " : x.rAct === "lower" ? "↓ " : "";
      setHTML(tr.querySelector(".c-rec"), x.rAct === "ok" ? '<span class="muted">Keep ' + Math.round(x.p.now) + " mm³</span>" :
        arrow + x.rec + " mm³" + (x.rCap ? " *" : "") + '<span class="sub">+' + x.am + "% suggested</span>");
      var cc = tr.querySelector(".c-cell"); if (cc) setText(cc, ok ? "–" : x.cell + " (×" + x.p.mult + ")");
      var aft;
      if (ok) aft = '<span class="muted">No change</span>';
      else if (!on) aft = '<span class="muted">Not ticked</span>';
      else {
        var dd = flushState.each && x.p.count ? x.dg / x.p.count : x.dg, gg = flushState.each ? (Math.abs(dd) < 1 ? Math.abs(dd).toFixed(2) + " g" : g(Math.abs(dd))) : g(Math.abs(dd));
        aft = '<span class="pill ok">Clean</span><span class="sub">' + (!x.p.count ? "not used in this slice" : (dd < 0 ? "−" : "+") + gg + " flush" + (flushState.each ? " each" : "")) + "</span>";
      }
      setHTML(tr.querySelector(".c-after"), aft);
      tr.querySelector(".rowtip").setAttribute("data-tip", explain(x));
    });
    var d = after - now;
    setText($("fs-now"), g(now));
    setText($("fs-after"), g(after));
    var fd = $("fs-d"); fd.className = d <= 0 ? "st-ok" : "st-warn"; setText(fd, Math.abs(d) < 0.05 ? "no change" : (d < 0 ? "−" : "+") + g(Math.abs(d)));
    setText($("fs-risk"), riskNow + " → " + riskAfter);
    setText($("fcount"), String(ticked));
    var nb = $("nb-flush"); nb.hidden = !nused; setText(nb, String(nused));
    var fall = $("fall"); if (fall) fall.checked = anyOn && allOn;
    flushState.picks = picks;
    var tc = $("ftcount"); if (tc) setText(tc, String(testBands(picks)));
  }
  var contTimer = null, contPatch = {};
  function saveCont(kind, key, v) {  // saved a moment after typing stops; the plugin then re-checks the slice quietly
    if (kind) { contPatch[kind] = contPatch[kind] || {}; contPatch[kind][key] = v; }
    clearTimeout(contTimer);
    contTimer = setTimeout(function () { orca.postMessage({ type: "flush_contingency", patch: contPatch }); contPatch = {}; }, 900);
  }
  function wireCin(r, sel, kind) {
    Array.prototype.forEach.call(document.querySelectorAll(sel), function (el) {
      var key = el.getAttribute("data-key");
      el.addEventListener("input", function () {
        var t = el.value.trim(), v = t === "" ? null : Math.max(0, Math.min(100, Math.round(+t)));
        if (v == null || isNaN(v)) { v = null; delete flushState.cont[kind][key]; } else flushState.cont[kind][key] = v;
        saveCont(kind, key, v);
        flushTable(r);
      });
    });
  }
  function flushWire(r) {
    if (!$("fbody")) return;
    flushTable(r);
    wireCin(r, "#fbody input.cpair", "by_pair");
    $("fper").addEventListener("change", function () {
      flushState.each = this.checked;
      try { localStorage.setItem("purgatory.fper", flushState.each ? "each" : "print"); } catch (err) {}
      flushTable(r);
    });
    $("fbody").addEventListener("click", function (e) {
      var b = e.target.closest(".usesug"); if (!b) return;
      var inp = b.closest("tr").querySelector("input.cpair");
      inp.value = b.getAttribute("data-v"); inp.dispatchEvent(new Event("input"));
    });
    Array.prototype.forEach.call(document.querySelectorAll("#fbody .fpick"), function (c) {
      c.addEventListener("change", function () {
        var k = c.getAttribute("data-k"); if (c.checked) delete flushState.off[k]; else flushState.off[k] = true;
        flushTable(r);
      });
    });
    $("fall").addEventListener("change", function () {
      var on = $("fall").checked;
      (flushState.keys || []).forEach(function (k) { if (on) delete flushState.off[k]; else flushState.off[k] = true; });
      flushTable(r);
    });
    $("ftest").addEventListener("click", function () {
      var p = flushState.picks || [];
      $("ftresult").textContent = p.length ? "Writing the test project…" : "Tick at least one colour swap.";
      $("ftkey").innerHTML = "";
      if (p.length) orca.postMessage({ type: "flush_test", picks: p });
    });
    $("fapply").addEventListener("click", function () {
      var p = flushState.picks || [];
      $("fresult").textContent = p.length ? "Writing the project copy…" : "Tick at least one value.";
      if (p.length) orca.postMessage({ type: "flush_apply", picks: p });
    });
  }

  // ---- Calibrate
  var cal = null, calPick = {}, calRes = null, calOpen = false, calOther = false;
  function calRows() {
    var by = {}, out = [];
    ((cal && cal.pairs) || []).forEach(function (c) { by[c.key] = c; });
    ((lastReport && lastReport.calibration && lastReport.calibration.pairs) || []).forEach(function (p) {
      var c = by[p.key];
      out.push({ p: p, st: c ? c.status : "new", next: c ? c.next : null, proven: c ? c.proven : null, n: c ? (c.tests || []).length : 0, src: c ? c.source : "" });
    });
    return out.filter(function (x) { return x.p.count > 0 || x.st !== "new"; })
      .sort(function (a, b) { return b.p.count - a.p.count || a.p.frm.index - b.p.frm.index || a.p.to.index - b.p.to.index; }).slice(0, 60);
  }
  function calStatus(x) {
    if (x.st === "proven") return '<span class="calst ok">Proven ' + Math.round(x.proven) + " mm³</span>" + (x.src === "imported" ? '<br><span class="sub">imported</span>' : "");
    if (x.st === "no_cut") return '<span class="calst">Keep Orca\'s</span>';
    if (x.st === "testing") return '<span class="calst run">Next test ' + Math.round(x.next) + " mm³</span>" + '<br><span class="sub">' + x.n + " of 4 tests done</span>";
    var start = Math.max(Math.round(x.p.floor || 60), 5 * Math.round(0.7 * x.p.orca / 5));
    return '<span class="calst">Not tested</span><br><span class="sub">starts at ' + start + " mm³</span>";
  }
  function calSide(b, side) {
    var t = b[side]; if (!t) return "<td class=\"muted\">–</td>";
    var from = side === "ab" ? b.a : b.b, to = side === "ab" ? b.b : b.a;
    return "<td>" + (side === "ab" ? "Right" : "Left") + " half: " + fname(to) + '<br><span class="sub">after ' + sw(from) + esc(from.index) + " at " + Math.round(t.value) + " mm³</span></td>" +
      '<td><select class="calsel" data-band="' + b.band + '" data-side="' + side + '"><option value="">Not sure</option><option value="clean">Clean</option><option value="bleed">Streaks</option></select></td>';
  }
  function renderCal() {
    var el = $("v-cal"); if (!el) return;
    var h = '<h3 style="margin-top:0">Flush calibration</h3><div class="note" style="margin:-4px 0 10px">Find the lowest flush each swap really needs. Print a test, mark the blocks, repeat until each swap is proven.</div>';
    var pend = cal && cal.pending;
    if (pend) {
      h += '<div class="advice"><div class="t"><span>Mark the test made ' + esc(pend.made) + "</span></div>" +
        '<div class="d">Block 1 is front left, then left to right, row by row. Ignore the bottom layer. Check each half where the colours meet. Not sure? Leave it.</div>' +
        '<table class="tkey"><tr><th class="n">Block</th><th></th><th>Half to check</th><th>Result</th><th>Half to check</th><th>Result</th></tr>' +
        pend.bands.map(function (b) {
          return '<tr><td class="n">' + b.band + '</td><td><span class="tband"><i style="background:' + esc(b.a.colour) + '"></i><i style="background:' + esc(b.b.colour) + '"></i></span></td>' +
            calSide(b, "ba") + calSide(b, "ab") + "</tr>";
        }).join("") + "</table>" +
        '<div style="margin-top:8px"><button id="cmark" type="button">Save results</button> <button id="cdisc" type="button">Discard this test</button></div></div>';
    }
    var rows = calRows(), risky = rows.filter(function (x) { return x.p.risk; }), other = rows.filter(function (x) { return !x.p.risk; });
    function calTable(list) {
      return "<table><thead><tr><th></th><th>Colour swap</th><th class=\"n\">Times</th><th class=\"n\">Orca's value</th><th class=\"n\">Calibration</th><th></th></tr></thead><tbody>" +
        list.map(function (x) {
          var can = x.st === "new" || x.st === "testing";
          return "<tr><td>" + (can ? '<input type="checkbox" class="cpick" data-k="' + esc(x.p.key) + '"' + (calPick[x.p.key] ? " checked" : "") + ">" : "") + '</td><td class="fpair">' +
            swap(fname(x.p.frm), fname(x.p.to)) + '</td><td class="n">' + (x.p.count || "–") + '</td><td class="n">' + x.p.orca + ' mm³</td><td class="n">' + calStatus(x) + "</td><td>" +
            (x.st !== "new" ? '<button type="button" class="cre" data-k="' + esc(x.p.key) + '">' + (x.st === "testing" ? "Start over" : "Test again") + "</button>" : "") + "</td></tr>";
        }).join("") + "</tbody></table>";
    }
    if (!lastReport) h += '<div class="empty">Slice a plate to pick swaps to calibrate.</div>';
    else if (!rows.length) h += '<div class="note">No flushing swaps in this slice.</div>';
    else {
      h += "<h3>Swaps that may bleed</h3>" + (risky.length ? calTable(risky) : '<div class="note">None in this slice.</div>');
      if (other.length) h += '<div class="advice fold' + (calOther ? " open" : "") + '" id="cother" style="margin-top:12px"><div class="t"><span><span class="chev">›</span>Other swaps</span>' +
        '<span class="save">' + other.length + "</span></div><div class=\"body\"><div>" + calTable(other) + "</div></div></div>";
      h += '<div style="margin-top:8px"><button id="cmake" type="button">Make a calibration test with <span id="ccount">0 blocks</span></button>' +
        (pend ? ' <span class="note">This replaces the unmarked test above.</span>' : "") + '<div class="note" id="ctime" style="margin-top:6px"></div><div class="note" id="cresult" style="margin-top:6px"></div></div>' +
        '<div class="note" style="margin-top:6px">Tip: calibrating every swap, not just the risky ones, has the potential to save the most printing time.</div>';
    }
    var saved = (cal && cal.pairs) || [];
    h += '<div class="advice fold' + (calOpen ? " open" : "") + '" id="csaved" style="margin-top:16px"><div class="t"><span><span class="chev">›</span>Saved values</span>' +
      '<span class="save">' + saved.filter(function (c) { return c.status === "proven"; }).length + " proven</span></div>" +
      '<div class="body"><div><div class="note" style="margin-top:8px">Calibrated swaps appear here once you mark a test. Proven values are used exactly as printed.</div>' +
      '<div class="fctl" style="margin-top:8px"><button id="cexp" type="button">Export</button> <button id="cimp" type="button">Import</button><input id="cfile" type="file" accept=".json,application/json" hidden></div>';
    if (!saved.length) h += '<div class="note">Nothing calibrated yet.</div>';
    else h += "<table><thead><tr><th>Printer</th><th>Colour swap</th><th class=\"n\">Orca's value</th><th class=\"n\">Result</th><th>Last test</th><th></th></tr></thead><tbody>" +
      saved.map(function (c) {
        var f = { index: "", name: (c.from && c.from.name) || "?", colour: (c.from && c.from.colour) || "#888" }, t = { index: "", name: (c.to && c.to.name) || "?", colour: (c.to && c.to.colour) || "#888" };
        return "<tr><td>" + esc(c.printer) + (c.nozzle ? " · " + esc(c.nozzle) + " mm" : "") + "</td><td>" + swap(sw(f) + esc(f.name), sw(t) + esc(t.name)) + '</td><td class="n">' +
          (c.orca != null ? Math.round(c.orca) + " mm³" : "–") + '</td><td class="n">' + calStatus({ st: c.status, proven: c.proven, next: c.next, n: (c.tests || []).length, src: c.source, p: { orca: c.orca } }) +
          "</td><td style=\"white-space:nowrap\">" + esc(c.date || "–") + '</td><td><button type="button" class="cdel" data-k="' + esc(c.key) + '">Remove</button></td></tr>';
      }).join("") + "</tbody></table>";
    h += "</div></div></div>";
    h += '<div class="note" id="cnote">' + esc((cal && cal.note) || "") + "</div>";
    el.innerHTML = h;
    if (calRes && $("cresult")) { $("cresult").className = "note " + (calRes.ok ? "st-ok" : "st-warn"); $("cresult").textContent = calRes.text + (calRes.path ? " " + calRes.path : ""); }
    $("csaved").querySelector(".t").addEventListener("click", function () { calOpen = !calOpen; $("csaved").classList.toggle("open", calOpen); });
    if ($("cother")) $("cother").querySelector(".t").addEventListener("click", function () { calOther = !calOther; $("cother").classList.toggle("open", calOther); });
    var nb = $("nb-cal"); nb.hidden = !pend; nb.style.display = pend ? "" : "none"; nb.textContent = pend ? "!" : "";
    function count() {
      var seen = {}, n = 0;
      rows.forEach(function (x) { if (calPick[x.p.key]) { var k = Math.min(x.p.frm.index, x.p.to.index) + "-" + Math.max(x.p.frm.index, x.p.to.index); if (!seen[k]) { seen[k] = 1; n++; } } });
      if ($("ccount")) $("ccount").textContent = Math.min(n, 10) + (Math.min(n, 10) === 1 ? " block" : " blocks");
      if ($("ctime")) setText($("ctime"), n ? "About " + hm(calTime(Math.min(n, 10))) + " of printing, mostly colour changes (estimate)." : "");
    }
    function calTime(n) {  // one swap per layer, plus a little printing per layer
      var t = (lastReport && lastReport.time) || {}, L = (lastReport.calibration || {}).layers || 5, v = 0, k = 0;
      rows.forEach(function (x) { if (calPick[x.p.key]) { v += x.next || Math.max(x.p.floor || 60, 0.7 * x.p.orca); k++; } });
      var swap = (t.load_s || 30) + (t.unload_s || 30) + (k ? v / k : 200) / (t.flush_speed || 10);
      return n * L * (swap + 15) + 300;
    }
    count();
    Array.prototype.forEach.call(el.querySelectorAll(".cpick"), function (c) {
      c.addEventListener("change", function () { var k = c.getAttribute("data-k"); if (c.checked) calPick[k] = 1; else delete calPick[k]; count(); });
    });
    Array.prototype.forEach.call(el.querySelectorAll(".cre"), function (b) {
      b.addEventListener("click", function () { orca.postMessage({ type: "cal", act: "retest", key: b.getAttribute("data-k") }); });
    });
    Array.prototype.forEach.call(el.querySelectorAll(".cdel"), function (b) {
      b.addEventListener("click", function () { orca.postMessage({ type: "cal", act: "forget", key: b.getAttribute("data-k") }); });
    });
    if ($("cmake")) $("cmake").addEventListener("click", function () {
      var keys = Object.keys(calPick);
      calRes = null; $("cresult").className = "note"; $("cresult").textContent = keys.length ? "Writing the test project…" : "Tick at least one colour swap.";
      if (keys.length) orca.postMessage({ type: "cal_test", keys: keys });
    });
    if ($("cmark")) $("cmark").addEventListener("click", function () {
      var marks = {};
      Array.prototype.forEach.call(el.querySelectorAll(".calsel"), function (s) {
        var b = s.getAttribute("data-band"); marks[b] = marks[b] || {}; marks[b][s.getAttribute("data-side")] = s.value;
      });
      orca.postMessage({ type: "cal", act: "mark", marks: marks });
    });
    if ($("cdisc")) $("cdisc").addEventListener("click", function () { orca.postMessage({ type: "cal", act: "discard" }); });
    $("cexp").addEventListener("click", function () { orca.postMessage({ type: "cal", act: "export" }); });
    $("cimp").addEventListener("click", function () { $("cfile").click(); });
    $("cfile").addEventListener("change", function () {
      var f = $("cfile").files[0]; if (!f) return;
      var rd = new FileReader(); rd.onload = function () { orca.postMessage({ type: "cal", act: "import", text: String(rd.result) }); }; rd.readAsText(f);
    });
  }
  function render(r, soft) {
    if (!r.changes) {
      out.innerHTML = '<div class="empty">This plate prints with a single filament, so there is no colour purge.</div>';
      ["v-flush", "v-changes", "v-filaments"].forEach(function (id) { $(id).innerHTML = '<div class="empty">Single filament: no colour changes.</div>'; });
      $("nb-flush").hidden = true;
      return;
    }
    var ci = 0;
    function timeCard(t) {
      if (!t) return "";
      var sub = t.saving_s > 0 ? (t.print_s ? "about " + Math.max(1, Math.round(100 * t.saving_s / t.print_s)) + "% of the " + hm(t.print_s) + " print" : "flush cuts + regrouping") :
        (t.change_s ? "changes take about " + hm(t.change_s) : "");
      return '<div class="card st" title="' + esc(timeBasis(t)) + '" style="--i:' + (ci++) + '"><div class="k">Time saved <span class="est">est.</span></div><div class="v">' +
        (t.saving_s > 0 ? "≈ " + hm(t.saving_s) : "–") + '</div><div class="s">' + esc(sub) + "</div></div>";
    }
    function card(k, v, s, hero) {
      return '<div class="card st' + (hero ? " hero" : "") + '" style="--i:' + (ci++) + '"><div class="k">' + esc(k) + '</div><div class="v">' + v +
        '</div><div class="s">' + (s || "") + '</div></div>';
    }
    var html = '<div class="cards">' +
      card("Purge waste", g(r.waste_g), r.waste_pct + "% of all filament", true) +
      card("Filament changes", esc(r.changes), r.purging_changes !== r.changes ? esc(r.purging_changes) + " needed a flush" :
           esc(r.layers_with_changes) + " of " + esc(r.layers) + " layers") +
      card(r.flush_in_tower ? "Flush (inside tower)" : "Flush", g(r.flush_g), r.has_matrix ? "from your flushing volumes" : "no flushing matrix in G-code") +
      card("Prime tower", g(r.tower_g), r.tower_g ? "" : "no tower") +
      card("Model", g(r.model_g), "parts, supports, brim") +
      card("Purge cost", '<span id="ov-wc">&ndash;</span>', '<span id="ov-wcs">see Costs</span>') +
      timeCard(r.time) + "</div>";
    if (r.advice.length) {
      html += "<h3>Suggested optimisations</h3>";
      var saved = r.advice.filter(function (a) { return a.saving_g; }).length;
      if (saved > 1) html += '<div class="note" style="margin:-4px 0 8px">Savings overlap, so they don\'t add up.</div>';
      r.advice.forEach(function (a, ai) {
        var to = { flush: "flush", flush_low: "flush", grouping: "filaments", split: "changes", tower: "changes" }[a.kind];
        html += '<div class="advice fold st" style="--i:' + (ai + 5) + '"><div class="t"><span><span class="chev">›</span>' + esc(a.title) + "</span>" +
          (a.saving_g ? '<span class="save">up to −' + g(a.saving_g) + (a.saving_s > 0 ? " · " + tsave(a.saving_s) : "") + "</span>" : "") +
          '</div><div class="body"><div><div class="d">' + esc(a.detail) +
          (a.saving_s > 0 ? " Time saved: about " + hm(a.saving_s) + (r.time && r.time.print_s ? " of the " + hm(r.time.print_s) + " print" : "") + " (estimate)." : "") + "</div>";
        if (a.groups && a.groups.length) {
          html += "<ul>" + a.groups.map(function (gr) {
            return "<li>" + fname(gr.filament) + ": " + esc(gr.objects.join(", ")) + (gr.more ? " +" + gr.more + " more" : "") + "</li>";
          }).join("") + "</ul>";
        }
        if (a.flush && a.flush.length) {
          html += "<ul>" + a.flush.map(function (f) {
            return "<li>" + fname(f.from) + " → " + fname(f.to) + (f.extruder_label ? " <span class=\"tag\">" + esc(f.extruder_label) + "</span>" : "") +
              ": " + esc(f.now_mm3) + " → <b>" + esc(f.suggested_mm3) + " mm³</b>, " + esc(f.count) + "×" +
              (f.saving_s > 0 ? ' <span class="tm">' + tsave(f.saving_s) + "</span>" : "") + "</li>";
          }).join("") + "</ul>";
        }
        if (a.moves && a.moves.length) {
          html += "<ul>" + a.moves.map(function (m) {
            return "<li>" + fname(m.filament) + ": " + esc(m.from) + " → <b>" + esc(m.to) + "</b>" +
              (a.moves.length > 1 && m.alone_g != null ? ' <span class="tm">on its own: ' + (m.alone_g >= 0 ? "−" : "+") + g(Math.abs(m.alone_g)) + (m.alone_s ? ", " + tsave(m.alone_s) : "") + "</span>" :
               m.alone_s ? ' <span class="tm">' + tsave(m.alone_s) + "</span>" : "") + "</li>";
          }).join("") + "</ul>";
        }
        if (to) html += '<div class="go"><button type="button" data-goto="' + to + '">' +
          { flush: "Open Flush Values", changes: "Open Colour Changes", filaments: "Open Filaments" }[to] + " →</button></div>";
        html += "</div></div></div>";
      });
      if (r.advice.some(function (a) { return a.saving_s > 0; })) html += '<div class="note">' + esc(timeBasis(r.time)) + "</div>";
    } else {
      html += '<h3>Suggested optimisations</h3><div class="advice"><div class="t">No optimisations found</div>' +
        '<div class="d">This slice already looks lean.</div></div>';
    }
    var ov = html; html = "";
    var fl = flushHTML(r);
    html = "<h3 style=\"margin-top:0\">Where the changes happen</h3>" +
      '<div class="chart-seg" id="cseg"><button data-c="bars" class="on">Changes per Layer</button><button data-c="tl">Filament Timeline</button></div>' +
      '<div class="chart on" data-c="bars">' + hist(r.histogram, r.filaments) + "</div>" +
      '<div class="chart" data-c="tl">' + timeline(r.timeline, r.filaments) + "</div>";
    if (r.busiest_layer) {
      html += '<div class="note" style="margin-top:4px">Busiest layer: ' + esc(r.busiest_layer.layer) +
        (r.busiest_layer.z != null ? " (Z " + r.busiest_layer.z.toFixed(2) + " mm)" : "") + " with " +
        esc(r.busiest_layer.changes) + (r.busiest_layer.changes === 1 ? " change" : " changes") + ".</div>";
    }
    html += '<div class="two"><div><h3>Costliest colour changes</h3>';
    if (r.transitions.length) {
      html += '<table><tr><th>From → to</th><th class="n">Times</th><th class="n">Each</th><th class="n">Total</th></tr>' +
        r.transitions.map(function (t) {
          return '<tr><td class="fpair">' + swap(fname(t.from), fname(t.to)) +
            (t.hint ? '<span class="tag">' + esc(t.hint) + "</span>" : "") + '</td><td class="n">' + t.count +
            '</td><td class="n">' + t.each_mm3 + ' mm³</td><td class="n">' + g(t.g) + "</td></tr>";
        }).join("") + "</table>";
    } else {
      html += '<div class="note">No flush was needed between the filaments used (each sat in its own hotend).</div>';
    }
    html += "</div><div><h3>Changes by object</h3>";
    html += '<table><tr><th>Object</th><th class="n">Changes</th><th class="n">Flush</th></tr>' +
      r.objects.map(function (o) {
        return "<tr><td>" + esc(o.name) + '</td><td class="n">' + o.changes + '</td><td class="n">' + g(o.g) + "</td></tr>";
      }).join("") + "</table></div></div>";
    var ch = html;
    html = "<h3 style=\"margin-top:0\">Filaments</h3><table><tr><th>Filament</th>" + (r.extruders > 1 ? "<th>Extruder</th>" : "") +
      '<th class="n">Model</th><th class="n">Tower</th><th class="n">Flushed into it</th></tr>' +
      r.filaments.map(function (f) {
        return "<tr><td>" + fname(f) + (f.type ? '<span class="tag">' + esc(f.type) + "</span>" : "") + "</td>" +
          (r.extruders > 1 ? "<td>" + esc(f.extruder) + "</td>" : "") +
          '<td class="n">' + g(f.model_g) + '</td><td class="n">' + g(f.tower_g) + '</td><td class="n">' + g(f.flush_g) + "</td></tr>";
      }).join("") + "</table>";
    if (r.grouping) {
      html += '<div class="note">Extruder grouping (' + esc(r.grouping.mode || "mode not in G-code") + "): modelled flush " +
        g(r.grouping.current_g) + " now, best found " + g(r.grouping.best_g) + " (" + esc(r.grouping.method) + ")" +
        (r.grouping.current_s ? "; changes take about " + hm(r.grouping.current_s) + " now, " + hm(r.grouping.best_s) + " regrouped (estimate)" : "") + ". Hotends assumed: " +
        esc(r.grouping.caps.join(", ")) + (r.grouping.caps_from_profile ? " (from the printer profile)." : ".") + "</div>";
    }
    html += '<div class="note">Figures come from the flushing volumes in this G-code. Purgatory never changes your G-code.</div>';
    out.innerHTML = '<div id="ov-live"></div>' + ov;
    if (!soft || !$("fbody")) $("v-flush").innerHTML = fl;
    $("v-changes").innerHTML = ch;
    $("v-filaments").innerHTML = html + '<div id="fil-live"></div>';
    if (!soft) { stagger($("v-flush"), "tr"); stagger($("v-changes"), "tr"); stagger($("v-filaments"), "tr"); }
    Array.prototype.forEach.call(document.querySelectorAll(".fold:not(#csaved):not(#cother) .t"), function (t) {
      t.addEventListener("click", function () { t.parentNode.classList.toggle("open"); });
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-goto]"), function (b) {
      b.addEventListener("click", function () { show(b.getAttribute("data-goto")); });
    });
    Array.prototype.forEach.call(document.querySelectorAll("#cseg button"), function (b) {
      b.addEventListener("click", function () {
        var c = b.getAttribute("data-c");
        Array.prototype.forEach.call(document.querySelectorAll("#cseg button"), function (x) { x.classList.toggle("on", x === b); });
        Array.prototype.forEach.call(document.querySelectorAll(".chart"), function (x) {
          x.classList.remove("on"); if (x.getAttribute("data-c") === c) { void x.offsetWidth; x.classList.add("on"); }
        });
        try { localStorage.setItem("purgatory.chart", c); } catch (e) {}
      });
    });
    try { var pc = localStorage.getItem("purgatory.chart"); if (pc === "tl") document.querySelector('#cseg button[data-c="tl"]').click(); } catch (e) {}
    scrubber(r.timeline, r.filaments);
    var bars = document.querySelectorAll(".hist g.bar");
    Array.prototype.forEach.call(bars, function (b, i) { b.style.setProperty("--i", i); });
    if (soft && $("fbody")) {
      // A quiet re-check after a contingency change: the Flush Values table is already showing the
      // same numbers, so leave it (and its inputs) alone and don't replay any entrance animation.
      return;
    }
    replay();
    flushWire(r);
  }
  // ---- printer link
  var live = null, pollTimer = null;
  var STATUS = { off: "Off", setup: "Needs an address or code", connecting: "Connecting…", waiting: "Connected, waiting for status…",
                 live: "Live", unreachable: "Can't reach the printer", auth: "Code refused", serial: "Serial number refused",
                 idle: "Paused while the tab was closed" };
  var costs = null, lastReport = null;
  function money(v, sym) {
    if (v == null) return "&ndash;";
    if (v > 0 && v < 0.005) return "&lt;" + esc(sym) + "0.01";
    return esc(sym) + v.toFixed(2);
  }
  // --- Savings history
  var hconfirm = null;
  function hdate(t, withTime) {
    if (!t) return "–";
    var d = new Date(t * 1000);
    var s = d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: d.getFullYear() !== new Date().getFullYear() ? "numeric" : undefined });
    return withTime ? s + " " + d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }) : s;
  }
  function hcost(list) {
    if (!list || !list.length) return "–";
    return list.map(function (c) { return money(c.v, c.symbol || (c.currency + " ")); }).join(" + ");
  }
  function hchart(rows) {
    // Running total of filament saved, in the order plates were first sliced.
    var pts = rows.slice().sort(function (a, b) { return a.first - b.first; });
    if (pts.length < 2) return "";
    var W = 1000, H = 200, L = 52, R = 10, T = 10, B = 24, run = 0, data = pts.map(function (r) { run += (r.g || 0) * r.count; return [r.first, run, r]; });
    var t0 = data[0][0], t1 = data[data.length - 1][0], lo = Math.min(0, Math.min.apply(null, data.map(function (d) { return d[1]; }))),
        hi = Math.max(1, Math.max.apply(null, data.map(function (d) { return d[1]; })));
    function x(t) { return L + (t1 > t0 ? (t - t0) / (t1 - t0) : 0.5) * (W - L - R); }
    function y(v) { return T + (hi - v) / (hi - lo) * (H - T - B); }
    var step = "M" + x(t0) + "," + y(0);
    data.forEach(function (d) { step += " L" + x(d[0]) + "," + y(d[1] - (d[2].g || 0) * d[2].count) + " L" + x(d[0]) + "," + y(d[1]); });
    var last = data[data.length - 1];
    var area = step + " L" + x(last[0]) + "," + y(0) + " Z";
    var ticks = [lo, (lo + hi) / 2, hi].map(function (v) {
      return '<line class="ax" x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '" stroke-dasharray="' + (v === 0 ? "" : "2 4") + '"/>' +
        '<text x="' + (L - 6) + '" y="' + (y(v) + 4) + '" text-anchor="end">' + Math.round(v) + " g</text>";
    }).join("");
    return '<svg class="hchart" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Filament saved over time">' + ticks +
      '<path class="ar" d="' + area + '"/><path class="ln" d="' + step + '"/>' +
      data.map(function (d) { return '<circle r="3.5" cx="' + x(d[0]) + '" cy="' + y(d[1]) + '"><title>' + esc(d[2].title) + ": " + g(d[2].g * d[2].count) + " (running total " + g(d[1]) + ")</title></circle>"; }).join("") +
      '<text x="' + L + '" y="' + (H - 6) + '">' + esc(hdate(t0)) + '</text><text x="' + (W - R) + '" y="' + (H - 6) + '" text-anchor="end">' + esc(hdate(t1)) + "</text></svg>";
  }
  function renderHistory(m) {
    var t = m.total, h = "", ci = 0;
    function card(k, v, s, hero) {
      return '<div class="card st' + (hero ? " hero" : "") + '" style="--i:' + (ci++) + '"><div class="k">' + k + '</div><div class="v">' + v + '</div><div class="s">' + (s || "") + "</div></div>";
    }
    var plates = m.rows.length;
    h += '<div class="cards">' +
      card("Filament saved", g(t.g), plates ? "over " + t.prints + " print" + (t.prints === 1 ? "" : "s") + " of " + plates + " plate" + (plates === 1 ? "" : "s") : "nothing yet", true) +
      card("Money saved", hcost(t.cost), t.cost.length ? "at each filament's price then" : "no prices yet") +
      card('Time saved <span class="est">est.</span>', t.s ? "≈ " + hm(t.s) : "–", "flushing time only") +
      card("Prints confirmed", esc(t.confirmed), t.confirmed ? "by the printer link" : "turn on the printer link to confirm") + "</div>";
    if (plates) {
      h += "<h3>Running total</h3>" + (hchart(m.rows) || '<div class="note" style="margin-top:0">The chart starts once two plates have savings.</div>');
      h += '<h3>Plates</h3><table class="htab"><tr><th>Plate</th><th>Sliced</th><th class="n">Prints</th><th class="n">Filament</th><th class="n">Money</th><th class="n">Time</th><th class="n">Swaps</th><th></th></tr>' +
        m.rows.map(function (r) {
          var neg = (r.g || 0) < 0 ? ' class="n neg"' : ' class="n"';
          return "<tr><td>" + esc(r.title) + (r.printer ? '<span class="tag">' + esc(r.printer.replace(/ \d\.\d nozzle$/, "")) + "</span>" : "") + "</td><td>" + esc(hdate(r.last, true)) + "</td>" +
            '<td class="n" title="' + (r.confirmed ? "Finished prints the printer link saw" : "Not confirmed: counted as one print") + '">' + (r.confirmed ? r.count + "× ✓" : "1") + "</td>" +
            "<td" + neg + ">" + (r.g < 0 ? "+" + g(-r.g * r.count) + " more" : g(r.g * r.count)) + "</td>" +
            "<td" + neg + ">" + (r.cost != null ? (r.cost < 0 ? "+" + money(-r.cost * r.count, r.symbol || "") + " more" : money(r.cost * r.count, r.symbol || "")) : "–") + "</td>" +
            "<td" + neg + ">" + (r.s ? (r.s < 0 ? "+" + hm(-r.s * r.count) + " more" : hm(r.s * r.count)) : "–") + "</td>" +
            '<td class="n" title="Colour swaps whose flush differs from the baseline">' + esc(r.swaps) + "</td>" +
            '<td><button type="button" class="rm" data-hrm="' + esc(r.key) + '" title="Remove this plate from the history">×</button></td></tr>';
        }).join("") + "</table>";
    }
    h += '<div class="hacts"><button type="button" id="h-base">Use this slice as the baseline</button>' +
      (plates ? '<button type="button" id="h-export">Export CSV</button>' : "") +
      '<button type="button" id="h-reset"' + (hconfirm === "reset" ? ' class="sure">Click again to clear everything' : ">Reset history") + "</button>" +
      (m.note ? '<span class="note" style="margin:0">' + esc(m.note) + "</span>" : "") + "</div>";
    h += '<div class="note">Each swap is compared with the first flush value Purgatory saw for it (' + esc(m.baselines) + " remembered). " +
      "Re-slicing replaces a plate's entry. Changed values before installing? Slice the original and click \"Use this slice as the baseline\".</div>";
    $("v-history").innerHTML = h;
    var el;
    if ((el = $("h-base"))) el.onclick = function () { hconfirm = null; orca.postMessage({ type: "history", act: "baseline" }); };
    if ((el = $("h-export"))) el.onclick = function () { hconfirm = null; orca.postMessage({ type: "history", act: "export" }); };
    if ((el = $("h-reset"))) el.onclick = function () {
      if (hconfirm === "reset") { hconfirm = null; orca.postMessage({ type: "history", act: "reset" }); }
      else { hconfirm = "reset"; renderHistory(m); setTimeout(function () { if (hconfirm === "reset") { hconfirm = null; renderHistory(m); } }, 5000); }
    };
    Array.prototype.forEach.call(document.querySelectorAll("[data-hrm]"), function (b) {
      b.onclick = function () { orca.postMessage({ type: "history", act: "remove", key: b.getAttribute("data-hrm") }); };
    });
    if (m.csv) {
      try {
        var a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([m.csv], { type: "text/csv" }));
        a.download = "purgatory-savings.csv"; document.body.appendChild(a); a.click(); a.remove();
      } catch (e) { /* the file is saved beside the settings either way */ }
    }
  }

  // --- Settings ▸ Timings
  var TLAB = { load: ["Load a filament", "s"], unload: ["Unload a filament", "s"], "switch": ["Switch nozzle", "s"],
               hotend: ["Change hotend", "s"], flush_speed: ["Flush speed", "mm³/s"] };
  function renderTimings(m) {
    var el = $("tbody");
    if (!el || (el.contains(document.activeElement) && document.activeElement.tagName === "INPUT")) return;
    if (!m.model) { el.innerHTML = '<div class="note" style="margin-top:0">Slice a plate to set timings for its printer.</div>'; return; }
    var rows = m.rows.filter(function (r) {
      return !(r.key === "switch" && !(m.extruders > 1)) && !(r.key === "hotend" && !m.rack && r.manual == null);
    });
    var h = '<div class="note" style="margin-top:0">Times for <b>' + esc(m.model) + "</b>. Purgatory uses these to estimate how long filament changes and flushing take.</div>" +
      '<ul class="tlist"><li><b>Printer profile:</b> the load and unload times from your Orca printer profile.</li>' +
      "<li><b>Measured:</b> with the printer link on, Purgatory times each filament change while you print. Once it has " + m.min + " or more, it uses the median, the middle value, so one slow change doesn't skew it.</li>" +
      "<li><b>Your value:</b> type a time to override both. Clear it to go back.</li>" +
      "<li><b>Using:</b> what Purgatory uses for each step. Your value comes first, then measured, then the profile.</li></ul>" +
      '<table class="ttab"><tr><th>Step</th><th class="n">Printer profile</th><th class="n">Measured</th><th class="n">Your value</th><th class="n">Using</th></tr>' +
      rows.map(function (r) {
        var u = TLAB[r.key][1];
        var meas = r.key === "flush_speed" ? '<span class="src">not measured</span>' :
          r.n ? r.measured + " " + u + '<span class="src">median of ' + r.n + " change" + (r.n === 1 ? "" : "s") + (r.n < m.min ? ", needs " + m.min : "") + "</span>" : "–";
        return "<tr><td>" + esc(TLAB[r.key][0]) + '</td><td class="n">' + (r.profile != null ? r.profile + " " + u : "–") +
          (r.profile_src === "assumed" ? '<span class="src">not in profile: assumed</span>' : "") + '</td><td class="n">' + meas + "</td>" +
          '<td class="n"><input type="number" min="0" step="0.1" data-tk="' + r.key + '" value="' + (r.manual != null ? r.manual : "") + '" placeholder="–"> ' + u + "</td>" +
          '<td class="n"><span class="using">' + (r.value != null ? r.value + " " + u : "–") + '</span><span class="src">' + esc(srcLabel(r.using)) + "</span></td></tr>";
      }).join("") + "</table>" +
      '<div class="hacts"><label class="chk"><input type="checkbox" id="t-meas"' + (m.use_measured ? " checked" : "") + "> Use measured times</label>" +
      '<button type="button" id="t-save">Save</button><button type="button" id="t-clear"' + (m.rows.some(function (r) { return r.n; }) || m.change.n ? "" : " disabled") + ">Clear measured times</button></div>";
    if (m.change.n) h += '<div class="note">A whole filament change on this printer takes about <b>' + hm(m.change.median) + "</b> (median of " + m.change.n + " measured), flushing included.</div>";
    h += '<div class="note"><b>Measuring.</b> ' + (m.link.kind === "octoprint" ? "OctoPrint doesn't report when a filament is unloading or loading, so changes can't be timed through it. Type your own times above. " :
      m.link.on ?
      "With the link on, Purgatory times each change while you print. " +
      (m.link.model ? "Changes measured on " + esc(m.link.host) + " are filed under " + esc(m.link.model) + "." : "Changes measured on " + esc(m.link.host) + " will be filed under the printer you last sliced for.") +
      (m.models.length > 1 ? ' <label>That printer is: <select id="t-link">' + m.models.map(function (x) { return "<option" + (x === (m.link.model || m.model) ? " selected" : "") + ">" + esc(x) + "</option>"; }).join("") + "</select></label>" : "") :
      'Turn on the printer link in <button type="button" class="linkbtn" data-settings="printer">Printer</button> and Purgatory will time real filament changes while you print.') +
      " Flush speed can't be measured: time a purge and type it in.</div>";
    el.innerHTML = h;
    $("t-save").onclick = function () {
      var man = {};
      Array.prototype.forEach.call(el.querySelectorAll("[data-tk]"), function (i) { if (i.value.trim() !== "") man[i.getAttribute("data-tk")] = i.value; });
      orca.postMessage({ type: "timings", act: "save", model: m.model, manual: man, use_measured: $("t-meas").checked });
    };
    $("t-clear").onclick = function () { orca.postMessage({ type: "timings", act: "clear_measured", model: m.model }); };
    if ($("t-link")) $("t-link").onchange = function () { orca.postMessage({ type: "timings", act: "link_model", value: this.value }); };
  }

  function renderCosts(m) {
    costs = m;
    var sym = m.symbol, t = m.total, h = "";
    window.purgCcy = m.settings.currency;
    var cc = $("ap-ccur"); if (cc && !cc.dataset.touched) cc.value = m.settings.currency;
    var ow = $("ov-wc"), ows = $("ov-wcs");
    if (ow) { ow.innerHTML = t ? money(t.waste, sym) : "&ndash;"; ows.innerHTML = t ? "of " + money(t.all, sym) + " to print" : "no prices yet"; }
    if (!m.rows.length) { $("v-costs").innerHTML = '<div class="empty">Slice a plate first.</div>'; return; }
    var ci = 0;
    function timeCard(t) {
      if (!t) return "";
      var sub = t.saving_s > 0 ? (t.print_s ? "about " + Math.max(1, Math.round(100 * t.saving_s / t.print_s)) + "% of the " + hm(t.print_s) + " print" : "flush cuts + regrouping") :
        (t.change_s ? "changes take about " + hm(t.change_s) : "");
      return '<div class="card st" title="' + esc(timeBasis(t)) + '" style="--i:' + (ci++) + '"><div class="k">Time saved <span class="est">est.</span></div><div class="v">' +
        (t.saving_s > 0 ? "≈ " + hm(t.saving_s) : "–") + '</div><div class="s">' + esc(sub) + "</div></div>";
    }
    function card(k, v, s, hero) {
      return '<div class="card st' + (hero ? " hero" : "") + '" style="--i:' + (ci++) + '"><div class="k">' + esc(k) + '</div><div class="v">' + v + '</div><div class="s">' + (s || "") + "</div></div>";
    }
    if (t) {
      h += '<div class="cards">' + card("Print cost", money(t.all, sym), t.complete ? "model and waste" : t.priced + " of " + m.rows.length + " filaments priced", true) +
        card("Model", money(t.model, sym), "parts, supports, brim") +
        card("Purge waste", money(t.waste, sym), (t.all ? Math.round(100 * t.waste / t.all) : 0) + "% of the cost") +
        (t.save > 0 ? card("Could save", money(t.save, sym), "with the suggested flush values") : "") + "</div>";
      if (t.all > 0) h += '<div class="cbar" title="Model and purge waste cost per filament">' + m.rows.map(function (r) {
        return (r.model_cost ? '<i style="width:' + (100 * r.model_cost / t.all) + "%;background:" + esc(r.colour) + '" title="' + esc(r.index + ". " + r.name) + ' model"></i>' : "");
      }).join("") + m.rows.map(function (r) {
        return (r.waste_cost ? '<i style="width:' + (100 * r.waste_cost / t.all) + "%;background:repeating-linear-gradient(135deg," + esc(r.colour) + " 0 3px,transparent 3px 6px)" + '" title="' + esc(r.index + ". " + r.name) + ' waste"></i>' : "");
      }).join("") + "</div>";
    } else {
      h += '<div class="note" style="margin-top:0">No prices yet. Type one below, or add one in the filament profile.</div>';
    }
    h += '<table class="ctab"><tr><th>Filament</th><th class="n">Price per kg</th>' +
      '<th class="n">Model</th><th class="n">Waste</th><th class="n">Cost</th></tr>' +
      m.rows.map(function (r) {
        return "<tr><td>" + fname(r) + (r.type ? '<span class="tag">' + esc(r.type) + "</span>" : "") + "</td>" +
          '<td class="n"><input class="pr" type="number" min="0" step="0.01" data-k="' + esc(r.key) + '" value="' + (r.typed ? r.price_kg : "") +
          '" placeholder="' + (r.price_kg != null && !r.typed ? r.price_kg.toFixed(2) : "none") + '"><span class="src">' + esc(r.source || "No price") + "</span></td>" +
          '<td class="n">' + g(r.model_g) + "<span class=\"src\">" + money(r.model_cost, sym) + '</span></td><td class="n">' + g(r.waste_g) + "<span class=\"src\">" + money(r.waste_cost, sym) +
          '</span></td><td class="n">' + money(r.model_cost == null ? null : r.model_cost + r.waste_cost, sym) + "</td></tr>";
      }).join("") + "</table>";
    h += '<div class="note">Waste is flush plus prime tower. Type a price to override it.</div>';
    $("v-costs").innerHTML = h;
    stagger($("v-costs"), "tr");
    Array.prototype.forEach.call(document.querySelectorAll("#v-costs input.pr"), function (el) {
      el.addEventListener("change", function () { orca.postMessage({ type: "costs", act: "override", key: el.getAttribute("data-k"), price: el.value }); });
    });
  }

  var KNAME = { bambu: "Bambu Lab", klipper: "Klipper", octoprint: "OctoPrint" };
  function kindHelp(k) {
    $("pcode-l").textContent = k === "klipper" || k === "octoprint" ? "API key" : "Access code";
    $("pcode").placeholder = k === "klipper" ? "Only if Moonraker asks for one" : k === "octoprint" ? "OctoPrint ▸ Settings ▸ Application Keys" : "From the printer's network settings";
    Array.prototype.forEach.call(document.querySelectorAll(".bb"), function (el) { el.style.display = k === "bambu" ? "" : "none"; });
    $("phelp").textContent = k === "bambu" ? "Turn on LAN mode, then enter the IP and access code (Settings ▸ Network). Newer firmware may need Developer mode." :
      k === "klipper" ? "Enter the address you use for Mainsail or Fluidd." :
      k === "octoprint" ? "Enter the OctoPrint address and an API key. It can confirm finished prints, but can't see the MMU." : "";
  }
  function pollLive() {
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
    if (live && live.snap.link.kind !== "off") pollTimer = setInterval(function () {
      if (document.visibilityState !== "hidden") orca.postMessage({ type: "live_poll" });
    }, 4000);
  }
  function renderLive(m) {
    live = m;
    var sn = m.snap, k = sn.link.kind, chip = $("pchip");
    if (!$("psetup").dataset.touched) {
      $("pkind").value = k; $("phost").value = sn.link.host; $("pserial").value = sn.link.serial;
      $("pcode").placeholder = sn.link.has_code ? "Saved (leave blank to keep)" : ""; kindHelp(k);
      if (sn.link.has_code) $("pcode").placeholder = "Saved (leave blank to keep)";
    }
    var ovl = $("ov-live"), fl = $("fil-live"), gd = $("nb-gear");
    if (k === "off") { chip.style.display = "none"; $("nb-printer").hidden = true; gd.hidden = true;
      $("pbody").innerHTML = "Optional: check your AMS or MMU matches the slice.";
      if (ovl) ovl.innerHTML = "";
      if (fl) fl.innerHTML = '<div class="note">Check what\'s loaded: ' +
        '<button type="button" class="linkbtn" data-settings="printer">Settings ▸ Printer</button>.</div>';
      return; }
    chip.style.display = ""; chip.className = "chip" + (sn.status === "live" ? " live" : /auth|serial|unreachable|setup/.test(sn.status) ? " bad" : "");
    var nd = $("nb-printer"); nd.hidden = false;
    var bad = /auth|serial|unreachable|setup/.test(sn.status) || m.problems;
    nd.className = "ndot" + (sn.status === "live" && !m.problems ? " live" : bad ? " bad" : "");
    gd.hidden = !bad; gd.className = "ndot gdot bad";
    $("pchip-t").textContent = "Printer: " + (STATUS[sn.status] || sn.status);
    var h = "<div>" + esc(KNAME[k] || k) + " at " + esc(sn.link.host) + " · " + esc(STATUS[sn.status] || sn.status) +
      (sn.error && sn.status !== "live" ? " (" + esc(sn.error) + ")" : "") + (sn.source ? " · " + esc(sn.source) : "") + "</div>";
    if (sn.slots.length) {
      h += '<div class="slots">' + sn.slots.map(function (s) {
        return '<div class="slot' + (s.empty ? " empty" : "") + '"><div class="sid">' + esc(s.id) + (s.tools && s.tools.length ? " · T" + s.tools.join(",T") : "") +
          (s.extruder != null ? " · " + (s.extruder === 0 ? "Left" : "Right") : "") + "</div>" +
          (s.empty ? "Empty" : '<span class="sw" style="background:' + esc(s.colour) + '"></span>' + esc(s.name || s.type || "?")) +
          (s.remain != null && !s.empty ? ' <span class="sid">' + esc(s.remain) + "%</span>" : "") + "</div>";
      }).join("") + "</div>";
    } else if (sn.note) h += '<div class="note">' + esc(sn.note) + "</div>";
    var mt = "";
    if (m.matches.length) {
      mt = '<table><tr><th>Slice filament</th><th>Best match on the printer</th><th>Check</th></tr>' + m.matches.map(function (r) {
        var slot = r.slot && !r.slot.empty ? '<span class="sw" style="background:' + esc(r.slot.colour) + '"></span>' + esc(r.slot.id + " " + (r.slot.name || r.slot.type)) : "–";
        return "<tr><td>" + fname(r.filament) + (r.filament.type ? '<span class="tag">' + esc(r.filament.type) + "</span>" : "") + "</td><td>" + slot +
          '</td><td class="' + (r.status === "ok" ? "st-ok" : "st-warn") + '">' + (r.status === "ok" ? "✓ " : "⚠ ") +
          esc(r.notes.length ? r.notes.join(". ") : "Loaded") + "</td></tr>";
      }).join("") + "</table>";
      h += mt;
    }
    if (m.moves.length) {
      h += '<div class="note">Regrouping check: ' + m.moves.map(function (mv) {
        var side = mv.to_index === 0 ? "Left" : "Right", ok = mv.loaded_sides.indexOf(mv.to_index) >= 0;
        return "Filament " + esc(mv.filament) + " → " + side + (mv.alone_s > 0 ? " " + tsave(mv.alone_s) : "") +
          (ok ? " (already loaded there ✓)" : " (not loaded on the " + side.toLowerCase() + " yet)");
      }).join("; ") + ".</div>";
    }
    $("pbody").innerHTML = h;
    // Keep the checks where people look: the Filaments tab, and a warning on the Overview.
    var state = esc(KNAME[k] || k) + " · " + esc(STATUS[sn.status] || sn.status);
    if (fl) fl.innerHTML = '<h3>Loaded on your printer <span class="tag">' + state + '</span></h3>' +
      (mt || '<div class="note" style="margin-top:0">' + (sn.status === "live" ? "Nothing to compare yet." : "Waiting for the printer's status.") + "</div>") +
      '<div class="note"><button type="button" class="linkbtn" data-settings="printer">Printer settings</button></div>';
    if (ovl) ovl.innerHTML = m.problems ? '<div class="advice warnbox"><div class="t"><span>⚠ Check your printer: ' + m.problems + " filament" + (m.problems === 1 ? " needs" : "s need") +
      " a look before you print</span></div>" + '<div class="d">' + m.matches.filter(function (r) { return r.status !== "ok"; }).map(function (r) {
        return fname(r.filament) + ": " + esc(r.notes.join(". ") || "not loaded");
      }).join("<br>") + '</div><div class="go"><button type="button" data-goto="filaments">See Filaments</button> ' +
      '<button type="button" data-settings="printer">Printer settings</button></div></div>' : "";
    Array.prototype.forEach.call(document.querySelectorAll("#ov-live [data-goto]"), function (b) {
      b.addEventListener("click", function () { show(b.getAttribute("data-goto")); });
    });
  }
  $("pkind").addEventListener("change", function () { $("psetup").dataset.touched = "1"; kindHelp($("pkind").value); });
  ["phost", "pserial", "pcode"].forEach(function (id) { $(id).addEventListener("input", function () { $("psetup").dataset.touched = "1"; }); });
  $("pform").addEventListener("submit", function (e) {
    e.preventDefault();
    orca.postMessage({ type: "link_save", link: { kind: $("pkind").value, host: $("phost").value, serial: $("pserial").value, code: $("pcode").value } });
    $("pcode").value = ""; delete $("psetup").dataset.touched;
  });
  $("poff").addEventListener("click", function () { orca.postMessage({ type: "link_off" }); delete $("psetup").dataset.touched; });
  $("pchip").addEventListener("click", function () { window.purgSettings("printer"); });
  kindHelp("off");

  orca.onMessage(function (m) {
    if (!m) return;
    if (m.type === "flush_tested") {
      var tr = document.getElementById("ftresult");
      if (tr) { tr.className = "note " + (m.ok ? "st-ok" : "st-warn"); tr.textContent = m.text + (m.path ? " " + m.path : ""); }
      if (m.ok && document.getElementById("ftkey")) document.getElementById("ftkey").innerHTML = testKey(m, lastReport && lastReport.filaments);
      return;
    }
    if (m.type === "calibration") {
      cal = m; renderCal();
      if (m.export) {
        var a = document.createElement("a");
        a.href = URL.createObjectURL(new Blob([m.export], { type: "application/json" }));
        a.download = "purgatory-calibration.json"; document.body.appendChild(a); a.click(); a.remove();
      }
      return;
    }
    if (m.type === "cal_tested") {
      if (m.ok) calPick = {};
      calRes = m; renderCal();
      return;
    }
    if (m.type === "flush_applied") {
      var fr = document.getElementById("fresult");
      if (fr) { fr.className = m.ok ? "st-ok" : "st-warn"; fr.textContent = m.text + (m.path ? " " + m.path : ""); }
      return;
    }
    if (m.type === "costs") { renderCosts(m); return; }
    if (m.type === "history") { renderHistory(m); return; }
    if (m.type === "timings") { renderTimings(m); return; }
    if (m.type === "live") { var was = live && live.snap.link.kind; renderLive(m); if (was !== m.snap.link.kind) pollLive(); return; }
    if (m.type === "status") { sub.textContent = m.text; if (m.clear) { out.innerHTML = '<div class="empty">' + esc(m.text) + "</div>";
      ["v-flush", "v-changes", "v-filaments"].forEach(function (id) { $(id).innerHTML = '<div class="empty">' + esc(m.text) + "</div>"; }); } }
    else if (m.type === "report") {
      sub.textContent = (m.title ? m.title + " · " : "") + "analysed " + m.when + (m.seconds != null ? " in " + m.seconds + " s" : "");
      lastReport = m.report;
      try { render(m.report, m.soft); renderCal(); if (costs) renderCosts(costs); if (live) renderLive(live); } catch (e) { out.innerHTML = '<div class="empty">Could not draw the report: ' + esc(e) + "</div>"; }
      if (live && live.snap.link.kind !== "off") orca.postMessage({ type: "live_poll" });
    } else if (m.type === "error") { sub.textContent = m.text; }
  });
  document.getElementById("refresh").addEventListener("click", function () { orca.postMessage({ type: "refresh" }); });
  orca.postMessage({ type: "ready" });
})();

  // Tell the browser whether the page is light or dark, so native controls (dropdown lists,
  // scrollbars, number spinners) are drawn to match whatever theme is showing.
  (function () {
    function lum(c) {
      var m = /rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)/.exec(c || "");
      return m ? (0.2126 * m[1] + 0.7152 * m[2] + 0.0722 * m[3]) / 255 : 1;
    }
    function sync() {
      var dark = lum(getComputedStyle(document.body).backgroundColor) < 0.5;
      var want = dark ? "dark" : "light";
      if (document.documentElement.style.colorScheme !== want) document.documentElement.style.colorScheme = want;
    }
    sync();
    var mo = new MutationObserver(function () { requestAnimationFrame(sync); });
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["class", "style", "data-theme"] });
    mo.observe(document.body, { attributes: true, attributeFilter: ["class", "style"] });
  })();
</script>
</body></html>
"""


# Plugin glue

_state = {"page": None, "last": None, "path": None, "title": "", "busy": False, "pending": None,
          "sig": None, "lock": threading.Lock()}



# Savings history

HISTORY_FILE = _data_dir() / "history.json"
HISTORY_MAX = 500
_hist_lock = threading.Lock()


def _hist_blank():
    return {"version": 1, "baseline": {}, "records": {}, "since": None}


def histLoad():
    try:
        d = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _hist_blank()
    if not isinstance(d, dict):
        return _hist_blank()
    out = _hist_blank()
    out["since"] = d.get("since") if isinstance(d.get("since"), (int, float)) else None
    for k, v in (d.get("baseline") or {}).items():
        if isinstance(k, str) and isinstance(v, dict) and _num(v.get("mm3")) is not None:
            out["baseline"][k] = {"mm3": float(v["mm3"]), "t": v.get("t"), "src": str(v.get("src", ""))[:40]}
    for k, v in (d.get("records") or {}).items():
        if isinstance(k, str) and isinstance(v, dict):
            out["records"][k] = v
    return out


def histSave(d):
    try:
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = HISTORY_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.replace(tmp, HISTORY_FILE)
    except OSError:
        log.exception("Could not save the savings history")


def plate_key(title):
    """Re-slices of the same plate share a key; the applied copy shares its original's key."""
    t = str(title or "").lower().replace(COPY_SUFFIX.lower(), "").replace(TEST_SUFFIX.lower(), "")
    return re.sub(r"[^a-z0-9]+", "", t) or "plate"


def _pair_hkey(p):
    return f"{p['extruder']}|{p.get('pkey') or ''}"


def histBase(report, src="first seen", replace=False):
    """Remember the flush for each swap in this slice, unless already known (or replace=True)."""
    if not report or not report.get("has_matrix"):
        return 0
    added = 0
    with _hist_lock:
        d = histLoad()
        now = time.time()
        for p in report.get("flush_pairs") or []:
            k = _pair_hkey(p)
            if not p.get("pkey") or (k in d["baseline"] and not replace):
                continue
            d["baseline"][k] = {"mm3": round(float(p["now"]), 1), "t": now, "src": src}
            added += 1
        if d["since"] is None:
            d["since"] = now
        if added:
            histSave(d)
    return added


def histSaving(report, base, prices=None, fspeed=None):
    """(mm3, grams, cost, seconds, swaps) saved by this slice against the baseline."""
    prices = prices or {}
    fspeed = fspeed or ((report.get("time") or {}).get("flush_speed")) or DEFAULT_FLUSH_SPEED
    mm3 = g = cost = 0.0
    swaps = 0
    priced = True
    for p in report.get("flush_pairs") or []:
        b = base.get(_pair_hkey(p))
        if not b or not p.get("count"):
            continue
        dv = (b["mm3"] - float(p["now"])) * p["count"]
        if abs(dv) < 0.5:
            continue
        swaps += 1
        mm3 += dv
        gg = dv * float(p.get("gpm") or 0.00124)
        g += gg
        price = prices.get(p["to"]["index"])
        if price is None:
            priced = False
        else:
            cost += gg * price / 1000.0
    return {"mm3": round(mm3), "g": round(g, 2), "cost": round(cost, 4) if priced and swaps else None,
            "s": round(mm3 / fspeed), "swaps": swaps}


def histRecord(msg, costs=None):
    """Called after each analysis: learn new baselines, then store this plate's saving."""
    report = msg.get("report") if msg else None
    if not report or not report.get("ok") or not report.get("has_matrix") or not report.get("changes"):
        return None
    histBase(report)
    prices, cur, sym = {}, None, None
    if costs:
        cur, sym = costs.get("currency"), costs.get("symbol")
        for row in costs.get("rows") or []:
            if row.get("price_kg") is not None:
                prices[row["index"]] = row["price_kg"]
    with _hist_lock:
        d = histLoad()
        sv = histSaving(report, d["baseline"], prices)
        key = plate_key(msg.get("title"))
        rec = d["records"].get(key)
        if rec is None and sv["swaps"] == 0:
            return None
        now = time.time()
        rec = rec or {"first": now, "prints": []}
        rec.update(title=str(msg.get("title") or "Plate")[:120], last=now, mm3=sv["mm3"], g=sv["g"], cost=sv["cost"],
                   currency=cur, symbol=sym, s=sv["s"], swaps=sv["swaps"], changes=report.get("changes"),
                   flush_g=report.get("flush_g"), printer=str(report.get("printer") or "")[:80])
        d["records"][key] = rec
        if len(d["records"]) > HISTORY_MAX:
            for k in sorted(d["records"], key=lambda k: d["records"][k].get("last") or 0)[:len(d["records"]) - HISTORY_MAX]:
                d["records"].pop(k, None)
        histSave(d)
    return key


def _norm_job(name):
    n = re.sub(r"(\.(gcode|3mf|bgcode))+$", "", str(name or "").lower().strip())
    return plate_key(n)


def histPrintDone(job):
    """The printer link saw a print finish: credit the plate it most likely was."""
    j = _norm_job(job)
    if len(j) < 3:
        return None
    with _hist_lock:
        d = histLoad()
        best = None
        for k, r in d["records"].items():
            t = plate_key(r.get("title"))
            if t and (t in j or j in t):
                if best is None or (r.get("last") or 0) > (d["records"][best].get("last") or 0):
                    best = k
        if best is None:
            return None
        prints = d["records"][best].setdefault("prints", [])
        now = time.time()
        if prints and now - prints[-1] < 600:   # the same finish reported twice
            return best
        prints.append(now)
        histSave(d)
    log.info("Savings history: print of %s finished", best)
    return best


def histMsg():
    d = histLoad()
    rows, tot = [], {"g": 0.0, "mm3": 0.0, "s": 0.0, "cost": {}, "prints": 0, "confirmed": 0}
    for k, r in d["records"].items():
        n = len(r.get("prints") or []) or 1
        confirmed = bool(r.get("prints"))
        tot["g"] += (r.get("g") or 0) * n
        tot["mm3"] += (r.get("mm3") or 0) * n
        tot["s"] += (r.get("s") or 0) * n
        tot["prints"] += n
        tot["confirmed"] += len(r.get("prints") or [])
        if r.get("cost") is not None and r.get("currency"):
            c = tot["cost"].setdefault(r["currency"], {"symbol": r.get("symbol") or "", "v": 0.0})
            c["v"] += r["cost"] * n
        rows.append(dict(r, key=k, count=n, confirmed=confirmed))
    rows.sort(key=lambda r: -(r.get("last") or 0))
    tot = {"g": round(tot["g"], 1), "mm3": round(tot["mm3"]), "s": round(tot["s"]), "prints": tot["prints"],
           "confirmed": tot["confirmed"],
           "cost": [{"currency": c, "symbol": v["symbol"], "v": round(v["v"], 2)} for c, v in tot["cost"].items()]}
    return {"type": "history", "rows": rows, "total": tot, "baselines": len(d["baseline"]), "since": d["since"],
            "file": str(HISTORY_FILE)}


def histCsv():
    d = histMsg()
    out = ["plate,first sliced,last sliced,prints,confirmed by printer,flush saved mm3 (each),filament saved g (each),"
           "time saved s (each),cost saved (each),currency,swaps changed,printer"]

    def q(v):
        v = "" if v is None else str(v)
        return '"' + v.replace('"', '""') + '"' if any(c in v for c in ',"\n') else v
    for r in d["rows"]:
        out.append(",".join(q(x) for x in (
            r.get("title"), time.strftime("%Y-%m-%d %H:%M", time.localtime(r.get("first") or 0)),
            time.strftime("%Y-%m-%d %H:%M", time.localtime(r.get("last") or 0)), r["count"], "yes" if r["confirmed"] else "no",
            r.get("mm3"), r.get("g"), r.get("s"), r.get("cost"), r.get("currency"), r.get("swaps"), r.get("printer"))))
    return "\n".join(out) + "\n"


def histAction(data):
    act = data.get("act")
    if act == "reset":
        with _hist_lock:
            histSave(_hist_blank())
        last = _state.get("last")
        if last:   # start again from the current slice as the new baseline
            histBase(last["report"], "reset")
    elif act == "remove":
        with _hist_lock:
            d = histLoad()
            d["records"].pop(str(data.get("key")), None)
            histSave(d)
    elif act == "baseline":
        last = _state.get("last")
        if not last:
            return dict(histMsg(), note="Slice a plate first.")
        n = histBase(last["report"], "set by you", replace=True)
        histRecord(last, costsMsg())
        return dict(histMsg(), note=f"This slice's {n} flush value{'s' if n != 1 else ''} are now the baseline.")
    elif act == "export":
        dst = HISTORY_FILE.with_name("purgatory-savings.csv")
        try:
            dst.write_text(histCsv(), encoding="utf-8")
        except OSError as exc:
            return dict(histMsg(), note=f"Couldn't write the CSV: {exc}")
        return dict(histMsg(), csv=histCsv(), note=f"Saved {dst}")
    return histMsg()



# Change timings: your own values, times measured on your printer, or the printer profile

TIMINGS_FILE = _data_dir() / "timings.json"
TIM_KEYS = ("load", "unload", "switch", "hotend", "flush_speed")
TIM_LIMITS = {"load": (1, 600), "unload": (1, 600), "switch": (0, 300), "hotend": (0, 600), "flush_speed": (0.5, 100)}
TIM_MIN_SAMPLES = 3
TIM_MAX_SAMPLES = 40
# Bambu "stg_cur" stage codes (as used by Bambu Studio / Home Assistant integrations).
BAMBU_STAGE = {22: "unload", 24: "load", 4: "change", 7: "change", 14: "change"}
HH_ACTION = {"unloading": "unload", "unloading ext": "unload", "forming tip": "unload", "cutting tip": "unload",
             "cutting filament": "unload", "loading": "load", "loading ext": "load", "purging": "flush",
             "selecting": "change", "homing": "change", "checking": "change", "heating": "change"}
_tim_lock = threading.RLock()
_meas = {"phase": None, "since": 0.0, "span": None, "phases": {}}


def timLoad():
    try:
        d = json.loads(TIMINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    out = {"printers": {}, "links": {}}
    for model, e in (d.get("printers") or {}).items():
        if not isinstance(model, str) or not isinstance(e, dict):
            continue
        man = {k: float(v) for k, v in (e.get("manual") or {}).items()
               if k in TIM_KEYS and _num(v) is not None and TIM_LIMITS[k][0] <= float(v) <= TIM_LIMITS[k][1]}
        meas = {k: [float(x) for x in v if _num(x) is not None][-TIM_MAX_SAMPLES:]
                for k, v in (e.get("measured") or {}).items() if k in ("load", "unload", "change", "flush") and isinstance(v, list)}
        out["printers"][model[:80]] = {"manual": man, "measured": meas, "use_measured": e.get("use_measured", True) is not False}
    out["links"] = {str(k)[:120]: str(v)[:80] for k, v in (d.get("links") or {}).items() if v}
    return out


def timSave(d):
    try:
        TIMINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = TIMINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.replace(tmp, TIMINGS_FILE)
    except OSError:
        log.exception("Could not save the timings")


def _median(v):
    s = sorted(v)
    n = len(s)
    return (s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2) if n else None


def timFor(model):
    """{key: (value, label)} for the keys you set or the link measured; missing keys use the profile."""
    with _tim_lock:
        e = timLoad()["printers"].get(model or "") or {}
    out = {}
    for k in TIM_KEYS:
        if k in e.get("manual", {}):
            out[k] = (e["manual"][k], "you")
        elif e.get("use_measured", True) and len(e.get("measured", {}).get(k) or []) >= TIM_MIN_SAMPLES:
            out[k] = (round(_median(e["measured"][k]), 1), f"measured ×{len(e['measured'][k])}")
    return out


def _link_key(cfg):
    return f"{cfg.get('kind')}|{cfg.get('host')}"


def measPhase(phase, printing, now=None):
    """Feed in the printer's current change phase (unload, load, flush, change or None)."""
    now = time.time() if now is None else now
    if not printing:
        _meas.update(phase=None, since=now, span=None, phases={})
        return
    if phase == _meas["phase"]:
        return
    prev, since = _meas["phase"], _meas["since"]
    if prev in ("unload", "load", "flush"):
        _meas["phases"][prev] = _meas["phases"].get(prev, 0.0) + (now - since)
    done = []
    if prev is None and phase is not None:
        _meas["span"], _meas["phases"] = now, {}
    elif phase is None and _meas["span"] is not None:
        total = now - _meas["span"]
        ph = _meas["phases"]
        if ("unload" in ph or "load" in ph) and 5 <= total <= 1200:
            done.append(("change", total))
            for k, v in ph.items():
                lo, hi = TIM_LIMITS.get(k, (1, 600))
                if lo <= v <= hi:
                    done.append((k, v))
        _meas["span"], _meas["phases"] = None, {}
    _meas["phase"], _meas["since"] = phase, now
    if done:
        measStore(done)


def measStore(samples, link_cfg=None):
    cfg = link_cfg or link_load()
    key = _link_key(cfg)
    with _tim_lock:
        d = timLoad()
        model = d["links"].get(key)
        if not model:
            last = _state.get("last")
            model = (last or {}).get("report", {}).get("printer_model") if last else None
            if not model:
                return None   # don't know which printer this is yet: slice once first
            d["links"][key] = model
        e = d["printers"].setdefault(model, {"manual": {}, "measured": {}, "use_measured": True})
        for k, v in samples:
            e["measured"].setdefault(k, []).append(round(v, 1))
            e["measured"][k] = e["measured"][k][-TIM_MAX_SAMPLES:]
        timSave(d)
    log.info("Measured a filament change on %s: %s", model, ", ".join(f"{k} {v:.0f}s" for k, v in samples))
    return model


def timMsg():
    last = _state.get("last")
    rep = (last or {}).get("report") or {}
    model = rep.get("printer_model") or ""
    with _tim_lock:
        d = timLoad()
    e = d["printers"].get(model) or {"manual": {}, "measured": {}, "use_measured": True}
    t = rep.get("time") or {}
    prof = t.get("profile") or {}
    rows = []
    for k in TIM_KEYS:
        m = e["measured"].get(k) or []
        rows.append({"key": k, "profile": prof.get(k), "profile_src": (t.get("profile_src") or {}).get(k),
                     "measured": round(_median(m), 1) if m else None, "n": len(m), "manual": e["manual"].get(k),
                     "using": (t.get("src") or {}).get(k), "value": t.get({"load": "load_s", "unload": "unload_s", "switch": "switch_s",
                                                                          "hotend": "hotend_s", "flush_speed": "flush_speed"}[k])})
    ch = e["measured"].get("change") or []
    cfg = link_load()
    lk = _link_key(cfg)
    return {"type": "timings", "model": model, "use_measured": e["use_measured"], "rows": rows,
            "change": {"median": round(_median(ch)) if ch else None, "n": len(ch)},
            "link": {"on": cfg["kind"] != "off", "kind": cfg["kind"], "host": cfg["host"], "model": d["links"].get(lk)},
            "models": sorted(set(d["printers"]) | ({model} if model else set())),
            "extruders": rep.get("extruders"), "rack": bool(t.get("hotend_s")), "min": TIM_MIN_SAMPLES}


def timUpdate(data):
    model = str(data.get("model") or "")[:80]
    act = data.get("act")
    with _tim_lock:
        d = timLoad()
        if act == "link_model":
            cfg = link_load()
            if data.get("value"):
                d["links"][_link_key(cfg)] = str(data["value"])[:80]
            timSave(d)
            return True
        if not model:
            return False
        e = d["printers"].setdefault(model, {"manual": {}, "measured": {}, "use_measured": True})
        if act == "save":
            man = {}
            for k, v in (data.get("manual") or {}).items():
                if k in TIM_KEYS and str(v).strip() != "" and _num(v) is not None:
                    lo, hi = TIM_LIMITS[k]
                    man[k] = round(min(hi, max(lo, float(v))), 1)
            e["manual"] = man
            e["use_measured"] = bool(data.get("use_measured", True))
        elif act == "clear_measured":
            e["measured"] = {}
        timSave(d)
    return True


def _settings():
    page = _state["page"]
    cfg = dict(DEFAULTS)
    if page is not None:
        try:
            raw = page.get_config()
            if raw:
                cfg.update(json.loads(raw) if isinstance(raw, str) else dict(raw))
        except Exception:
            log.exception("Could not read plugin config; using defaults")
    m = margin_load()
    if m is not None:
        cfg["flush_margin_pct"] = m
    cfg["flush_contingency"] = contLoad()
    return cfg


def _post(msg):
    page = _state["page"]
    if page is None:
        return
    try:
        page.post_message(msg)
    except Exception:
        log.exception("post_message failed")


def _notify(text):
    ui = getattr(getattr(orca, "host", None), "ui", None)
    push = getattr(ui, "push_notification", None)
    level = getattr(ui, "RegularNotificationLevel", None)
    if push is None or level is None:
        return
    try:
        push(level, text)
    except Exception:
        log.exception("push_notification failed")


def _run(path, title, quiet=False):
    """Analyse one G-code file."""
    with _state["lock"]:
        if _state["busy"]:
            _state["pending"] = (path, title, quiet)
            return
        _state["busy"] = True
    try:
        while True:
            settings = _settings()
            try:
                size = os.path.getsize(path)
            except OSError:
                _post({"type": "error", "text": "The sliced G-code file is no longer there."})
                break
            if size > float(settings.get("max_file_mb", 600)) * 1e6:
                _post({"type": "status", "text": f"G-code is {size / 1e6:.0f} MB, over the {settings.get('max_file_mb')} MB limit in the plugin config.", "clear": True})
                break
            _post({"type": "status", "text": "Analysing the slice…"})
            t0 = time.time()
            cached = _state.get("scan")
            if quiet in ("reuse", "recal") and cached and cached[0] == (path, size):
                scan = cached[1]
            else:
                scan = scan_gcode(path)
                _state["scan"] = ((path, size), scan)
            settings["timings"] = timFor(printerModel(scan["cfg"]))
            report = analyse(copy.deepcopy(scan), settings)
            secs = round(time.time() - t0, 1)
            msg = {"type": "report", "report": report, "title": title, "when": time.strftime("%H:%M"), "seconds": secs}
            if quiet == "reuse":
                msg["soft"] = True  # the page keeps its Flush Values table as it is, with no redraw
            _state["last"] = msg
            _state["path"] = path
            _post(msg)
            costs = costsMsg()
            _post(costs)
            if quiet not in ("reuse", "recal"):
                try:
                    histRecord(msg, costs)
                except Exception:
                    log.exception("Savings history: couldn't record this slice")
            _post(histMsg())
            _post(timMsg())
            _post(calMsg())
            log.info("Analysed %s in %.1fs: %d changes, %.1f g waste", path, secs, report["changes"], report["waste_g"])
            if not quiet and settings.get("notify", True) and report["changes"] and report["waste_g"] >= 1:
                best = max((a.get("saving_g") or 0 for a in report["advice"]), default=0)
                tip = f" Up to ~{best:.0f} g could be saved." if best >= 1 else ""
                _notify(f"Purgatory: {report['waste_g']:.0f} g purge ({report['waste_pct']:.0f}% of filament) "
                        f"over {report['changes']} filament changes.{tip} See the Purgatory tab.")
            with _state["lock"]:
                nxt = _state["pending"]
                _state["pending"] = None
                if nxt is None:
                    _state["busy"] = False
                    return
            path, title, quiet = nxt
    except Exception as exc:
        log.exception("Analysis failed")
        _post({"type": "error", "text": f"Analysis failed: {exc}"})
    with _state["lock"]:
        _state["busy"] = False


def _event_name(event):
    name = getattr(event, "name", None)
    return name if isinstance(name, str) else str(event).rsplit(".", 1)[-1]


class PurgatoryPage(orca.pages.PagesPluginCapabilityBase):
    """The Purgatory tab."""

    def __init__(self):
        super().__init__()
        _state["page"] = self

    def get_name(self):
        return PLUGIN_NAME

    def get_type(self):
        return orca.PluginType.Pages

    def get_default_config(self):
        return dict(DEFAULTS)

    def get_icon(self):
        return icon_path()

    def get_ui(self):
        return PAGE.replace("__LOGO__", LOGO_DATA_URI).replace("__LOOK__", json.dumps(load_look()))

    def on_message(self, arg0):
        try:
            data = json.loads(arg0) if isinstance(arg0, str) else arg0
            if not isinstance(data, dict):
                return
            if data.get("type") == "look_save":
                _post({"type": "look", "look": save_look(data.get("look"))})
                return
            kind = data.get("type")
            if kind == "ready":
                if _state["last"]:
                    _post(_state["last"])
                _post(costsMsg())
                _post(histMsg())
                _post(timMsg())
                _post(calMsg())
                _link["seen"] = time.monotonic()
                _link_sync()
                _post(linkMsg())
            elif kind == "live_poll":
                _link["seen"] = time.monotonic()
                _link_sync()
                _post(linkMsg())
            elif kind == "link_save":
                link_save(data.get("link"))
                _link["seen"] = time.monotonic()
                _link_sync()
                _post(linkMsg())
            elif kind == "link_off":
                link_save(dict(link_load(), kind="off"))
                _link_sync()
                _post(linkMsg())
            elif kind == "flush_margin":
                if margin_save(data.get("pct")) is not None and _state["path"]:
                    _bg(_run, _state["path"], _state["title"], "reuse")
            elif kind == "flush_contingency":
                contSave(data.get("patch"))
                if _state["path"]:
                    _bg(_run, _state["path"], _state["title"], "reuse")
            elif kind == "costs":
                _post(priceUpdate(data))
            elif kind == "history":
                _post(histAction(data))
            elif kind == "timings":
                timUpdate(data)
                _post(timMsg())
                if _state["path"] and data.get("act") != "link_model":
                    _bg(_run, _state["path"], _state["title"], "reuse")
            elif kind == "flush_test":
                _post(flush_test(data.get("picks")))
            elif kind == "flush_apply":
                _post(flush_apply(data.get("picks")))
            elif kind == "cal_test":
                _post(cal_test(data.get("keys")))
                _post(calMsg())
            elif kind == "cal":
                reply = calAction(data)
                _post(reply)
                if reply.get("changed") and _state["path"]:
                    _bg(_run, _state["path"], _state["title"], "recal")
            elif kind == "refresh":
                if _state["path"]:
                    _bg(_run, _state["path"], _state["title"], True)
                else:
                    _post({"type": "status", "text": "Nothing sliced yet — slice a plate first."})
        except Exception:
            log.exception("on_message failed")

    def on_lifecycle_event(self, event, ctx):
        # Runs on the slicing worker thread: hand off immediately, never touch the UI here.
        try:
            name = _event_name(event)
            if name == "SliceStarted":
                _post({"type": "status", "text": "Slicing…"})
                return
            if name != "GCodeExportFinished":
                return
            if _event_name(getattr(ctx, "code", "Ok")) != "Ok":
                return
            path = (getattr(ctx, "msg", "") or "").strip().splitlines()[0] if getattr(ctx, "msg", "") else ""
            if not path or not os.path.isfile(path):
                return
            sig = (os.path.getsize(path), getattr(ctx, "name", ""))
            # A plain "Export G-code" re-fires the event with the same content: don't notify twice.
            quiet = sig == _state["sig"]
            _state["sig"] = sig
            _state["title"] = getattr(ctx, "name", "") or ""
            _bg(_run, path, _state["title"], quiet)
        except Exception:
            log.exception("on_lifecycle_event failed")

    def on_load(self):
        log.info("%s %s loaded", PLUGIN_NAME, PLUGIN_VERSION)


@orca.plugin
class PurgatoryPlugin(orca.base):
    def register_capabilities(self):
        orca.register_capability(PurgatoryPage)
