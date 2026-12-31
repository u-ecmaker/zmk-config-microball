#!/usr/bin/env python3
"""Generate keymap diagrams, cheat sheet, and PDFs from the firmware config.

Source of truth:
  - config/microball.keymap
  - config/boards/shields/Test/microball.dtsi  (physical layout)
  - shield overlays / conf for encoder and trackball

Does not modify firmware behavior.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
KEYMAP_PATH = REPO_ROOT / "config" / "microball.keymap"
DTSI_PATH = REPO_ROOT / "config" / "boards" / "shields" / "Test" / "microball.dtsi"
JSON_PATH = REPO_ROOT / "config" / "microball.json"
JSON_COPY_PATH = REPO_ROOT / "config" / "microball" / "config" / "microball.json"
LEFT_OVERLAY = REPO_ROOT / "config" / "boards" / "shields" / "Test" / "microball_L.overlay"
RIGHT_OVERLAY = REPO_ROOT / "config" / "boards" / "shields" / "Test" / "microball_R.overlay"
LEFT_CONF = REPO_ROOT / "config" / "boards" / "shields" / "Test" / "microball_L.conf"
RIGHT_CONF = REPO_ROOT / "config" / "boards" / "shields" / "Test" / "microball_R.conf"
DRAWER_CONFIG = REPO_ROOT / "docs" / "keymap" / "keymap_drawer.yaml"
OUT_DIR = REPO_ROOT / "docs" / "keymap"
GEN_DIR = OUT_DIR / "generated"
KEYMAP_DRAWER_VERSION = "0.23.0"
WEASYPRINT_VERSION = "66.0"

SOURCE_FILES = [
    KEYMAP_PATH,
    DTSI_PATH,
    JSON_PATH,
    JSON_COPY_PATH,
    LEFT_OVERLAY,
    RIGHT_OVERLAY,
    LEFT_CONF,
    RIGHT_CONF,
    DRAWER_CONFIG,
    Path(__file__).resolve(),
    REPO_ROOT / "scripts" / "requirements-keymap-docs.txt",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def run(cmd: list[str], cwd: Path | None = None) -> None:
    subprocess.run(cmd, cwd=cwd or REPO_ROOT, check=True)


def keymap_bin() -> str:
    found = shutil.which("keymap")
    if not found:
        raise SystemExit("keymap コマンドが見つかりません。scripts/requirements-keymap-docs.txt を入れてください。")
    version = subprocess.check_output([found, "--version"], text=True).strip()
    if KEYMAP_DRAWER_VERSION not in version and version != KEYMAP_DRAWER_VERSION:
        # keymap-drawer prints just the version number on some installs
        pkg = subprocess.check_output(
            [sys.executable, "-c", "import importlib.metadata as m; print(m.version('keymap-drawer'))"],
            text=True,
        ).strip()
        if pkg != KEYMAP_DRAWER_VERSION:
            raise SystemExit(f"keymap-drawer {KEYMAP_DRAWER_VERSION} が必要です (found {pkg})")
    return found


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//.*?$", "", text, flags=re.M)
    return text


def matching_brace(text: str, open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    raise ValueError("unbalanced braces")


def extract_node_body(text: str, node_name: str) -> str:
    pattern = re.compile(rf"(?:^|\n)\s*{re.escape(node_name)}\s*\{{")
    match = pattern.search(text)
    if not match:
        raise ValueError(f"node {node_name} not found")
    open_idx = text.find("{", match.start())
    close_idx = matching_brace(text, open_idx)
    return text[open_idx + 1 : close_idx]


def child_node_names(body: str) -> list[str]:
    names: list[str] = []
    i = 0
    while i < len(body):
        match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\{", body[i:])
        if not match:
            break
        name = match.group(1)
        abs_open = i + match.end() - 1
        close = matching_brace(body, abs_open)
        if name not in {"keymap"}:
            names.append(name)
        i = close + 1
    return names


def extract_layer_names(keymap_text: str) -> list[str]:
    cleaned = strip_comments(keymap_text)
    body = extract_node_body(cleaned, "keymap")
    names = child_node_names(body)
    if not names:
        raise SystemExit("キーマップからレイヤー名を取得できませんでした")
    return names


def extract_defines(keymap_text: str) -> dict[str, str]:
    defines: dict[str, str] = {}
    for match in re.finditer(r"^#define\s+(\w+)\s+(.+)$", keymap_text, flags=re.M):
        defines[match.group(1)] = match.group(2).strip()
    return defines


def flatten_keys(layer_keys: list[Any]) -> list[Any]:
    flat: list[Any] = []
    for item in layer_keys:
        if isinstance(item, list):
            flat.extend(flatten_keys(item))
        else:
            flat.append(item)
    return flat


def key_tap(key: Any) -> str:
    if key is None:
        return ""
    if isinstance(key, str):
        return key
    if isinstance(key, dict):
        if key.get("type") == "trans":
            return "▽"
        return str(key.get("t") or key.get("tap") or "")
    return str(key)


def key_hold(key: Any) -> str:
    if isinstance(key, dict):
        return str(key.get("h") or key.get("hold") or "")
    return ""


def key_label(key: Any) -> str:
    tap = key_tap(key)
    hold = key_hold(key)
    if hold and tap and tap != "▽":
        return f"{tap} / {hold}"
    if hold:
        return hold
    return tap or "▽"


def parse_combos_from_keymap(keymap_text: str) -> list[dict[str, Any]]:
    cleaned = strip_comments(keymap_text)
    body = extract_node_body(cleaned, "combos")
    combos: list[dict[str, Any]] = []
    i = 0
    while True:
        match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\{", body[i:])
        if not match:
            break
        name = match.group(1)
        abs_open = i + match.end() - 1
        close = matching_brace(body, abs_open)
        node = body[abs_open + 1 : close]
        positions = [int(x) for x in re.search(r"key-positions\s*=\s*<([^>]+)>", node).group(1).split()]
        binding = re.search(r"bindings\s*=\s*<([^>]+)>", node).group(1).strip()
        layers_match = re.search(r"layers\s*=\s*<([^>]+)>", node)
        timeout_match = re.search(r"timeout-ms\s*=\s*<([^>]+)>", node)
        combos.append(
            {
                "name": name,
                "positions": positions,
                "binding": binding,
                "layers": layers_match.group(1).split() if layers_match else None,
                "timeout_ms": timeout_match.group(1) if timeout_match else None,
            }
        )
        i = close + 1
    return combos


def parse_macros(keymap_text: str) -> list[dict[str, str]]:
    cleaned = strip_comments(keymap_text)
    if "macros" not in cleaned:
        return []
    body = extract_node_body(cleaned, "macros")
    macros: list[dict[str, str]] = []
    i = 0
    while True:
        match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*:\s*[A-Za-z_][A-Za-z0-9_]*\s*\{", body[i:])
        if not match:
            match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\{", body[i:])
            if not match:
                break
        name = match.group(1)
        abs_open = i + match.end() - 1
        close = matching_brace(body, abs_open)
        node = body[abs_open + 1 : close]
        label_match = re.search(r'label\s*=\s*"([^"]+)"', node)
        compatible_match = re.search(r'compatible\s*=\s*"([^"]+)"', node)
        bindings_match = re.search(r"bindings\s*=\s*<(.*?)>;", node, flags=re.S)
        macros.append(
            {
                "name": name,
                "label": label_match.group(1) if label_match else name,
                "compatible": compatible_match.group(1) if compatible_match else "",
                "bindings": re.sub(r"\s+", " ", re.sub(r"[<>,]", " ", bindings_match.group(1))).strip()
                if bindings_match
                else "",
            }
        )
        i = close + 1
    return macros


def parse_sensor_bindings(keymap_text: str, layer_names: list[str]) -> dict[str, str]:
    cleaned = strip_comments(keymap_text)
    body = extract_node_body(cleaned, "keymap")
    result: dict[str, str] = {}
    i = 0
    names_iter = iter(layer_names)
    while True:
        match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\{", body[i:])
        if not match:
            break
        abs_open = i + match.end() - 1
        close = matching_brace(body, abs_open)
        node = body[abs_open + 1 : close]
        sensor = re.search(r"sensor-bindings\s*=\s*<([^>]+)>", node)
        layer_name = next(names_iter)
        if sensor:
            result[layer_name] = re.sub(r"\s+", " ", sensor.group(1)).strip()
        i = close + 1
    return result


KEY_ATTR_RE = re.compile(r"<&key_physical_attrs\s+([^>]+)>")
# Other rotated thumb keys in this dtsi use the key top-left as the rotation origin.
# A larger gap means the origin is not on the key, which swings the drawn key away.
ROTATION_ORIGIN_MAX_DELTA = 100
# Adjacent keys may share a thin edge after rotation. Larger penetration hides legends.
MAX_DRAW_OVERLAP = 0.05


def parse_physical_keys(dtsi_text: str) -> list[dict[str, int]]:
    keys: list[dict[str, int]] = []
    for raw in KEY_ATTR_RE.findall(dtsi_text):
        values = [int(token.strip("()")) for token in raw.split()]
        if len(values) != 7:
            raise SystemExit(f"key_physical_attrs の要素数が不正です: {raw}")
        w, h, x, y, r, rx, ry = values
        keys.append({"w": w, "h": h, "x": x, "y": y, "r": r, "rx": rx, "ry": ry})
    return keys


def dtsi_key_count(dtsi_text: str) -> int:
    return len(parse_physical_keys(dtsi_text))


def rotation_origin_needs_correction(key: dict[str, int]) -> bool:
    if key["r"] == 0:
        return False
    return math.hypot(key["rx"] - key["x"], key["ry"] - key["y"]) > ROTATION_ORIGIN_MAX_DELTA


def prepare_draw_layout(dtsi_text: str) -> tuple[str, list[dict[str, int]]]:
    """Return a drawing-only dtsi. Firmware coordinates stay unchanged."""
    corrections: list[dict[str, int]] = []
    keys = parse_physical_keys(dtsi_text)
    matches = list(KEY_ATTR_RE.finditer(dtsi_text))
    if len(matches) != len(keys):
        raise SystemExit("物理キー定義の解析に失敗しました")

    pieces: list[str] = []
    cursor = 0
    for index, (match, key) in enumerate(zip(matches, keys)):
        pieces.append(dtsi_text[cursor : match.start()])
        if rotation_origin_needs_correction(key):
            corrections.append(
                {
                    "position": index,
                    "x": key["x"],
                    "y": key["y"],
                    "r": key["r"],
                    "rx": key["rx"],
                    "ry": key["ry"],
                    "draw_rx": key["x"],
                    "draw_ry": key["y"],
                }
            )
            pieces.append(
                "<&key_physical_attrs "
                f"{key['w']} {key['h']} {key['x']} {key['y']} "
                f"{format_dts_int(key['r'])} {key['x']} {key['y']}>"
            )
        else:
            pieces.append(match.group(0))
        cursor = match.end()
    pieces.append(dtsi_text[cursor:])
    draw_text = "".join(pieces)
    assert_drawn_keys_do_not_cover(parse_physical_keys(draw_text))
    return draw_text, corrections


def format_dts_int(value: int) -> str:
    return f"({value})" if value < 0 else str(value)


def _rotate_point(origin: tuple[float, float], point: tuple[float, float], degrees: float) -> tuple[float, float]:
    radians = math.radians(degrees)
    dx = point[0] - origin[0]
    dy = point[1] - origin[1]
    return (
        origin[0] + dx * math.cos(radians) - dy * math.sin(radians),
        origin[1] + dx * math.sin(radians) + dy * math.cos(radians),
    )


def key_corners(key: dict[str, int]) -> list[tuple[float, float]]:
    x = key["x"] / 100
    y = key["y"] / 100
    w = key["w"] / 100
    h = key["h"] / 100
    corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    if key["r"]:
        origin = (key["rx"] / 100, key["ry"] / 100)
        corners = [_rotate_point(origin, corner, key["r"] / 100) for corner in corners]
    return corners


def polygon_penetration(a: list[tuple[float, float]], b: list[tuple[float, float]]) -> float:
    def axes(poly: list[tuple[float, float]]) -> list[tuple[float, float]]:
        result = []
        for i, (x1, y1) in enumerate(poly):
            x2, y2 = poly[(i + 1) % len(poly)]
            nx, ny = -(y2 - y1), x2 - x1
            length = math.hypot(nx, ny) or 1.0
            result.append((nx / length, ny / length))
        return result

    def project(poly: list[tuple[float, float]], axis: tuple[float, float]) -> tuple[float, float]:
        dots = [px * axis[0] + py * axis[1] for px, py in poly]
        return min(dots), max(dots)

    min_penetration = math.inf
    for axis in axes(a) + axes(b):
        amin, amax = project(a, axis)
        bmin, bmax = project(b, axis)
        overlap = min(amax, bmax) - max(amin, bmin)
        if overlap <= 0:
            return 0.0
        min_penetration = min(min_penetration, overlap)
    return min_penetration


def assert_drawn_keys_do_not_cover(keys: list[dict[str, int]]) -> None:
    corners = [key_corners(key) for key in keys]
    covered: list[str] = []
    for i in range(len(corners)):
        for j in range(i + 1, len(corners)):
            penetration = polygon_penetration(corners[i], corners[j])
            if penetration > MAX_DRAW_OVERLAP:
                covered.append(f"{i}-{j} ({penetration:.3f}u)")
    if covered:
        raise SystemExit("図のキーが重なっています: " + ", ".join(covered))


def json_layout_info(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text())
    layout = data["layouts"]["default_layout"]["layout"]
    sensors = data.get("sensors", [])
    return {
        "key_count": len(layout),
        "sensors": sensors,
        "first_key": layout[0],
        "thumb_keys": [k for k in layout if k.get("row") == 3],
    }


def conf_value(text: str, key: str) -> str | None:
    match = re.search(rf"^{re.escape(key)}=(.*)$", text, flags=re.M)
    return match.group(1).strip() if match else None


def overlay_prop(text: str, prop: str) -> str | None:
    match = re.search(rf"{re.escape(prop)}\s*=\s*<([^>]+)>", text)
    return match.group(1).strip() if match else None


def encoder_enabled(overlay_text: str, node: str) -> bool | None:
    body_match = re.search(rf"&{re.escape(node)}\s*\{{(.*?)\}};", overlay_text, flags=re.S)
    if not body_match:
        return None
    status = re.search(r'status\s*=\s*"([^"]+)"', body_match.group(1))
    if not status:
        return None
    return status.group(1) == "okay"


def describe_macro(macro: dict[str, str]) -> str:
    bindings = macro["bindings"]
    summary = summarize_macro_bindings(bindings)
    if summary:
        return f"{summary}。bindings: `{bindings}`"
    return f"bindings: `{bindings}`"


def summarize_macro_bindings(bindings: str) -> str:
    tokens = re.findall(r"&[A-Za-z0-9_]+(?:\s+[A-Za-z0-9_()]+)*", bindings)
    if not tokens:
        return ""
    parts: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token == "&macro_press":
            pressed: list[str] = []
            index += 1
            while index < len(tokens) and tokens[index].startswith("&kp "):
                pressed.append(tokens[index][4:])
                index += 1
            if pressed:
                parts.append("+".join(pressed) + " を押す")
            continue
        if token == "&macro_tap" and index + 1 < len(tokens) and tokens[index + 1].startswith("&kp "):
            parts.append(tokens[index + 1][4:] + " をタップ")
            index += 2
            continue
        if token == "&macro_release":
            released: list[str] = []
            index += 1
            while index < len(tokens) and tokens[index].startswith("&kp "):
                released.append(tokens[index][4:])
                index += 1
            if released:
                parts.append("+".join(released) + " を離す")
            continue
        if token.startswith("&to "):
            parts.append(f"レイヤー {token.split()[1]} へ移動")
        elif token == "&macro_param_1to1":
            parts.append("引数のキーを送る")
        elif token.startswith("&kp "):
            parts.append(token[4:] + " を送る")
        index += 1
    return "、".join(parts)


def md_escape(text: str) -> str:
    return text.replace("|", "\\|")


def write_yaml(path: Path, data: Any) -> None:
    path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )


def generate(out_root: Path) -> dict[str, Any]:
    os.environ.setdefault("SOURCE_DATE_EPOCH", "0")
    keymap_cmd = keymap_bin()
    keymap_text = KEYMAP_PATH.read_text(encoding="utf-8")
    dtsi_text = DTSI_PATH.read_text(encoding="utf-8")
    layer_names = extract_layer_names(keymap_text)
    defines = extract_defines(keymap_text)
    combos_src = parse_combos_from_keymap(keymap_text)
    macros = parse_macros(keymap_text)
    sensors = parse_sensor_bindings(keymap_text, layer_names)

    gen_dir = out_root / "generated"
    layers_dir = gen_dir / "layers"
    gen_dir.mkdir(parents=True, exist_ok=True)
    layers_dir.mkdir(parents=True, exist_ok=True)
    for stale_svg in layers_dir.glob("*.svg"):
        if stale_svg.stem not in layer_names:
            stale_svg.unlink()

    draw_dtsi_text, layout_corrections = prepare_draw_layout(dtsi_text)
    draw_dtsi_path = gen_dir / "microball-draw.dtsi"
    draw_dtsi_path.write_text(draw_dtsi_text, encoding="utf-8")

    parsed_yaml = gen_dir / "keymap.yaml"
    parse_cmd = [
        keymap_cmd,
        "-c",
        str(DRAWER_CONFIG),
        "parse",
        "-c",
        "14",
        "--layer-names",
        *layer_names,
        "-z",
        str(KEYMAP_PATH),
    ]
    parsed = subprocess.check_output(parse_cmd, cwd=REPO_ROOT)
    parsed_data = yaml.safe_load(parsed)
    parsed_data["layout"] = {"dts_layout": "docs/keymap/generated/microball-draw.dtsi"}
    write_yaml(parsed_yaml, parsed_data)

    draw_base = [
        keymap_cmd,
        "-c",
        str(DRAWER_CONFIG),
        "draw",
        "-d",
        str(draw_dtsi_path),
    ]
    run(draw_base + [str(parsed_yaml), "-o", str(gen_dir / "layers.svg")])

    # Per-layer diagrams without combo pages, so each layer stays readable.
    for layer_name in layer_names:
        layer_yaml = {
            "layout": parsed_data["layout"],
            "layers": {layer_name: parsed_data["layers"][layer_name]},
            "draw_config": {"separate_combo_diagrams": False},
        }
        tmp_yaml = gen_dir / f".{layer_name}.yaml"
        write_yaml(tmp_yaml, layer_yaml)
        run(draw_base + [str(tmp_yaml), "-o", str(layers_dir / f"{layer_name}.svg")])
        tmp_yaml.unlink()

    combo_yaml = {
        "layout": parsed_data["layout"],
        "layers": {"default_win": parsed_data["layers"]["default_win"]},
        "combos": parsed_data.get("combos", []),
        "draw_config": {"separate_combo_diagrams": True, "n_columns": 1},
    }
    combo_yaml_path = gen_dir / "combos.yaml"
    write_yaml(combo_yaml_path, combo_yaml)
    run(draw_base + [str(combo_yaml_path), "-o", str(gen_dir / "combos.svg")])

    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        raise SystemExit("rsvg-convert が見つかりません。librsvg2-bin を入れてください。")
    run([rsvg, "-f", "pdf", "-o", str(gen_dir / "layers.pdf"), str(gen_dir / "layers.svg")])
    run([rsvg, "-f", "pdf", "-o", str(gen_dir / "combos.pdf"), str(gen_dir / "combos.svg")])

    base_keys = flatten_keys(parsed_data["layers"][layer_names[0]])
    dtsi_keys = dtsi_key_count(dtsi_text)
    json_info = json_layout_info(JSON_PATH)
    json_copy_same = JSON_PATH.read_bytes() == JSON_COPY_PATH.read_bytes()

    left_overlay = LEFT_OVERLAY.read_text(encoding="utf-8")
    right_overlay = RIGHT_OVERLAY.read_text(encoding="utf-8")
    right_conf = RIGHT_CONF.read_text(encoding="utf-8")
    left_conf = LEFT_CONF.read_text(encoding="utf-8")

    automouse_layer = overlay_prop(right_overlay, "automouse-layer")
    scroll_layers = overlay_prop(right_overlay, "scroll-layers")
    left_encoder = encoder_enabled(left_overlay, "left_encoder")
    right_encoder = encoder_enabled(right_overlay, "right_encoder")

    analysis = {
        "layer_names": layer_names,
        "defines": defines,
        "key_count_keymap": len(base_keys),
        "key_count_dtsi": dtsi_keys,
        "json": json_info,
        "json_copy_same": json_copy_same,
        "combos": combos_src,
        "macros": macros,
        "sensors": sensors,
        "automouse_layer": automouse_layer,
        "scroll_layers": scroll_layers,
        "left_encoder": left_encoder,
        "right_encoder": right_encoder,
        "pmw3610": {
            "cpi": conf_value(right_conf, "CONFIG_PMW3610_CPI"),
            "orientation_180": conf_value(right_conf, "CONFIG_PMW3610_ORIENTATION_180"),
            "automouse_timeout_ms": conf_value(right_conf, "CONFIG_PMW3610_AUTOMOUSE_TIMEOUT_MS"),
            "scroll_tick": conf_value(right_conf, "CONFIG_PMW3610_SCROLL_TICK"),
            "movement_threshold": conf_value(right_conf, "CONFIG_PMW3610_MOVEMENT_THRESHOLD"),
        },
        "left_encoder_conf": "CONFIG_EC11=y" in left_conf,
        "parsed": parsed_data,
        "base_keys": base_keys,
        "layout_corrections": layout_corrections,
    }

    write_cheatsheet(out_root / "cheatsheet.md", analysis)
    write_layers_md(out_root / "layers.md", analysis)
    write_cheatsheet_pdf(out_root / "generated" / "cheatsheet.pdf", analysis)
    write_manifest(gen_dir / "manifest.json", analysis)
    return analysis


def layer_index_map(layer_names: list[str]) -> dict[str, int]:
    return {name: idx for idx, name in enumerate(layer_names)}


def write_cheatsheet(path: Path, analysis: dict[str, Any]) -> None:
    write_cheatsheet_body(path, analysis)


def layer_legend_lookup(layer_names: list[str]) -> dict[str, str]:
    cfg = yaml.safe_load(DRAWER_CONFIG.read_text(encoding="utf-8"))
    legend_map = (cfg.get("parse_config") or {}).get("layer_legend_map") or {}
    lookup = {name: name for name in layer_names}
    for name, legend in legend_map.items():
        lookup[str(legend)] = name
        lookup[name] = name
    return lookup


def collect_activations(analysis: dict[str, Any]) -> dict[str, str]:
    layer_names: list[str] = analysis["layer_names"]
    parsed = analysis["parsed"]
    lookup = layer_legend_lookup(layer_names)
    activations: dict[str, list[str]] = {name: [] for name in layer_names}
    activations[layer_names[0]].append("起動時のベース")

    for layer_name, keys in parsed["layers"].items():
        for idx, key in enumerate(flatten_keys(keys)):
            hold = key_hold(key)
            tap = key_tap(key)
            # Hold 凡例だけをレイヤー切替とみなす。Tap の "Win" などは default_win の短縮名と衝突する。
            hold_layer = lookup.get(hold)
            if hold_layer:
                activations[hold_layer].append(f"`{layer_name}` 位置 {idx} をホールド（Tap は {tap}）")

    for combo in analysis["combos"]:
        binding = combo["binding"]
        mo = re.search(r"&mo\s+(\w+)", binding)
        lt = re.search(r"&lt\s+(\w+)", binding)
        to = re.search(r"&to\s+(\w+)", binding)
        target = None
        if mo:
            target = mo.group(1)
        elif lt:
            target = lt.group(1)
        elif to:
            target = to.group(1)
        if target is None:
            continue
        if target.isdigit():
            target_name = layer_names[int(target)]
        elif target in layer_names:
            target_name = target
        elif target in analysis["defines"] and analysis["defines"][target].isdigit():
            target_name = layer_names[int(analysis["defines"][target])]
        else:
            continue
        pos = "+".join(str(p) for p in combo["positions"])
        activations[target_name].append(f"コンボ `{combo['name']}`（位置 {pos}）")

    if analysis["scroll_layers"]:
        for raw in analysis["scroll_layers"].split():
            if raw.isdigit() and int(raw) < len(layer_names):
                activations[layer_names[int(raw)]].append(
                    f"このレイヤー中はトラックボールがスクロール（`scroll-layers = <{analysis['scroll_layers']}>`）"
                )

    if analysis["automouse_layer"] and analysis["automouse_layer"] not in {"-1"}:
        raw = analysis["automouse_layer"]
        if raw.isdigit() and int(raw) < len(layer_names):
            activations[layer_names[int(raw)]].append("トラックボール移動で自動マウスレイヤー")
    else:
        if "MOUSE" in activations:
            activations["MOUSE"].append(
                "overlay に `automouse-layer` がなく、ドライバ既定は -1 のため自動では入らない"
            )

    return {name: " / ".join(items) if items else "キーマップ上の明示的な切替なし" for name, items in activations.items()}


def write_cheatsheet_body(path: Path, analysis: dict[str, Any]) -> None:
    layer_names: list[str] = analysis["layer_names"]
    parsed = analysis["parsed"]
    base_keys = analysis["base_keys"]
    activations = collect_activations(analysis)
    lines: list[str] = []
    lines += [
        "# microBall キーマップ早見表",
        "",
        "この早見表は `config/microball.keymap`、物理レイアウト `microball.dtsi`、shield の overlay / conf から自動生成しています。",
        "全レイヤー図は [layers.md](layers.md)、PDF は [generated/cheatsheet.pdf](generated/cheatsheet.pdf)、再生成手順は [README.md](README.md) を見てください。",
        "OS 別レイヤー（#2）は未実装です。共通操作と差分を分けるための置き場は [os-diff.md](os-diff.md) です。",
        "",
        f"キー数: キーマップ {analysis['key_count_keymap']} / 物理レイアウト {analysis['key_count_dtsi']}。",
        "",
        "## レイヤー一覧",
        "",
        "| 番号 | レイヤー | 役割 | 入り方 |",
        "|---|---|---|---|",
    ]
    roles = {
        "default_win": "Windows 向けベース",
        "default_iPad": "iPad 用の予約。現在は全キー透過",
        "SYMBOLS": "記号",
        "ARROW": "矢印・編集・仮想デスクトップ",
        "MOUSE": "マウスクリック",
        "SCROLL": "トラックボールをスクロールにする",
        "NUM": "数字と演算記号",
        "FUNCTION": "ファンクションキー",
        "bluetooth": "Bluetooth と bootloader",
    }
    for idx, name in enumerate(layer_names):
        lines.append(
            f"| {idx} | `{name}` | {roles.get(name, '（説明未登録）')} | {md_escape(activations.get(name, ''))} |"
        )

    lines += ["", "## default_win の Tap / Hold", "", "| 位置 | Tap | Hold |", "|---|---|---|"]
    for idx, key in enumerate(base_keys):
        tap = key_tap(key)
        hold = key_hold(key)
        if hold or not re.fullmatch(r"[A-Z]", tap or ""):
            lines.append(f"| {idx} | {md_escape(tap)} | {md_escape(hold) or '—'} |")

    lines += ["", "## コンボ", "", "コンボに `layers` 指定がないため、ZMK の既定どおり全レイヤーで有効です。timeout 未指定時は ZMK 既定値です。", "", "| 名前 | 位置 | ベース上のキー | 出力 |", "|---|---|---|---|"]
    parsed_combos = parsed.get("combos") or []
    for src, drawn in zip(analysis["combos"], parsed_combos):
        pos = ", ".join(str(p) for p in src["positions"])
        key_names = " + ".join(key_label(base_keys[p]) for p in src["positions"])
        output = key_label(drawn.get("k"))
        layer_note = "全レイヤー" if src["layers"] is None else " ".join(src["layers"])
        lines.append(
            f"| `{src['name']}` | {pos} | {md_escape(key_names)} | {md_escape(output)}（{layer_note}） |"
        )

    lines += ["", "## マクロと特殊 behavior", ""]
    lines.append("| 名前 | 内容 | 使用箇所 |")
    lines.append("|---|---|---|")
    usage = find_binding_usage(analysis)
    for macro in analysis["macros"]:
        used = usage.get(f"&{macro['name']}", "現行レイヤーからは未使用")
        lines.append(f"| `{macro['name']}` | {md_escape(describe_macro(macro))} | {md_escape(used)} |")
    lines.append("| `lt_to_layer_0` | hold で `&mo`、tap で `to_layer_0`。tapping-term 200 ms | 現行レイヤーからは未使用 |")
    lines.append("| `&mt` | flavor `balanced`、`quick-tap-ms = 0` | I/Ins、P/C+PrtSc、Z/LShift、//RShift |")
    lines.append("| `&lt` | 標準の layer-tap | Space/Sym、かな/Arrow、Bksp/Fn、英数/Num、K/Scroll、Grave/BT |")

    lines += ["", "## エンコーダ", ""]
    lines.append(f"- 左エンコーダ: 左 overlay で {'有効' if analysis['left_encoder'] else '無効または未設定'}。")
    if analysis["right_encoder"] is True:
        lines.append("- 右エンコーダ: 右 overlay で有効。")
    else:
        lines.append("- 右エンコーダ: dtsi で disabled。右 overlay では有効化していない。")
    if analysis["sensors"]:
        lines.append("- キーマップの `sensor-bindings`:")
        for layer, binding in analysis["sensors"].items():
            lines.append(f"  - `{layer}`: `{binding}`")
        lines.append("- `default_win` の `&scroll_up_down` はホイール上下。`ARROW` の encoder は Ctrl+PageUp / Ctrl+PageDown。")
    else:
        lines.append("- キーマップに sensor-bindings はありません。")
    lines.append("- `config/microball.json` の sensors は両方 `enabled: false` で、左 overlay の実態と一致しません。図の原本には使いません。")

    lines += ["", "## トラックボール", ""]
    pmw = analysis["pmw3610"]
    lines.append("- 右手側 PMW3610。ポインタ移動はベースレイヤーでも動作します。")
    orient = "有効" if pmw["orientation_180"] == "y" else pmw["orientation_180"]
    lines.append(f"- CPI: {pmw['cpi']}、向き 180 度: {orient}、scroll tick: {pmw['scroll_tick']}。")
    lines.append(f"- `scroll-layers = <{analysis['scroll_layers']}>`。SCROLL レイヤー中はボール操作がスクロールになります。")
    if analysis["automouse_layer"]:
        lines.append(f"- `automouse-layer = <{analysis['automouse_layer']}>`。")
    else:
        lines.append(
            "- overlay に `automouse-layer` はありません。Yu1812/zmk-pmw3610-driver の binding 既定は `-1` で、自動マウスレイヤーは無効です。"
        )
        lines.append(
            f"- `CONFIG_PMW3610_AUTOMOUSE_TIMEOUT_MS={pmw['automouse_timeout_ms']}` は設定されていますが、automouse-layer が無効な間は使われません。"
        )
    lines.append("- クリックは default_win の LClk / RClk、コンボの MB3 / MB4 / MB5、MOUSE レイヤーの MB1〜MB5 です。")
    lines.append("- MOUSE レイヤーへ入るキー操作は、現行キーマップと overlay からは見つかりません。")

    lines += ["", "## 自動解析できないこと・補足", ""]
    lines += [
        "- keymap-drawer は `#define MOUSE 4` などのマクロ展開後のレイヤー名を数字にします。生成時にキーマップ上のノード名へ戻しています。",
        "- マクロの内部手順、エンコーダ、トラックボール、automouse は keymap-drawer の対象外です。生成スクリプトが keymap / overlay / conf から補っています。",
        "- `default_iPad` は全キー `&trans` の予約レイヤーです。OS 切替や iPad 固有操作は #2 の範囲で、この生成物では実装しません。",
        "- 実機のトラックボール向き、エンコーダ方向、コンボの押しやすさは図だけでは確定できません。",
        "- ZMK Studio で実機側の配列を変えている場合、この図は Git 上の `.keymap` を表します。",
        "- dtsi 位置 41（かな / Arrow）は `<&key_physical_attrs 100 100 763 350 (-1000) 0 350>` で、回転原点 X が 0 です。他の回転親指キーは原点がキー左上です。このまま描くとキーが N の位置へ移動するため、図の生成時だけ原点を `(763, 350)` にしています。firmware の dtsi は変更していません。",
        "",
        "再生成: `SOURCE_DATE_EPOCH=0 python3 scripts/generate_keymap_docs.py`",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def find_binding_usage(analysis: dict[str, Any]) -> dict[str, str]:
    usage: dict[str, list[str]] = {}
    parsed = analysis["parsed"]
    # Use source keymap for raw binding names.
    text = KEYMAP_PATH.read_text(encoding="utf-8")
    cleaned = strip_comments(text)
    body = extract_node_body(cleaned, "keymap")
    layer_names = analysis["layer_names"]
    i = 0
    names_iter = iter(layer_names)
    while True:
        match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\{", body[i:])
        if not match:
            break
        abs_open = i + match.end() - 1
        close = matching_brace(body, abs_open)
        node = body[abs_open + 1 : close]
        layer_name = next(names_iter)
        for binding in re.findall(r"&([A-Za-z_][A-Za-z0-9_]*)", node):
            usage.setdefault(f"&{binding}", []).append(layer_name)
        i = close + 1
    return {key: ", ".join(dict.fromkeys(vals)) for key, vals in usage.items()}


def write_layers_md(path: Path, analysis: dict[str, Any]) -> None:
    lines = [
        "# microBall 全レイヤー図",
        "",
        "物理配置は `config/boards/shields/Test/microball.dtsi`、割り当ては `config/microball.keymap` から生成しています。",
        "dtsi の右親指キー（位置 41）は回転原点 `rx` が `0` のため、そのまま描くと N キーに重なります。図では他の親指キーと同じく原点をキー左上に合わせています。firmware の dtsi は変更していません。",
        "早見表は [cheatsheet.md](cheatsheet.md) です。コンボはレイヤー図に重ねず、[generated/combos.svg](generated/combos.svg) に分けています。",
        "",
        f"- 全レイヤー: [generated/layers.svg](generated/layers.svg) / [generated/layers.pdf](generated/layers.pdf)",
        f"- コンボ: [generated/combos.svg](generated/combos.svg) / [generated/combos.pdf](generated/combos.pdf)",
        "",
    ]
    for idx, name in enumerate(analysis["layer_names"]):
        lines += [
            f"## {idx}: {name}",
            "",
            f"![{name} レイヤー](generated/layers/{name}.svg)",
            "",
        ]
    lines += [
        "## コンボ",
        "",
        "![コンボ位置](generated/combos.svg)",
        "",
        "各コンボ図の赤いキーが同時押しの対象です。位置番号と出力は早見表を見てください。",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def html_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def write_cheatsheet_pdf(path: Path, analysis: dict[str, Any]) -> None:
    try:
        from weasyprint import HTML
        import weasyprint
    except ImportError as exc:
        raise SystemExit("weasyprint が見つかりません。scripts/requirements-keymap-docs.txt を入れてください。") from exc
    if weasyprint.__version__ != WEASYPRINT_VERSION:
        raise SystemExit(f"weasyprint {WEASYPRINT_VERSION} が必要です (found {weasyprint.__version__})")

    md = (path.parent.parent / "cheatsheet.md").read_text(encoding="utf-8")
    # Minimal Markdown to HTML for headings, tables, lists, paragraphs.
    # PDF では表を使わない。pdftotext の読み順が列幅とフォント環境で変わるため。
    html_body = markdown_to_html(md, linear_tables=True)
    font_face = pdf_font_face_css()
    html = f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="utf-8"/>
  <title>microBall キーマップ早見表</title>
  <style>
    {font_face}
    @page {{ size: A4; margin: 14mm; }}
    body {{ font-family: "KeymapDoc", "Noto Sans CJK JP", "Noto Sans", sans-serif; font-size: 10.5pt; color: #24292e; }}
    h1 {{ font-size: 18pt; }}
    h2 {{ font-size: 13pt; margin-top: 1.2em; }}
    .entry {{ border: 1px solid #d0d7de; padding: 6px 8px; margin: 0 0 6px; }}
    .entry div {{ margin: 1px 0; }}
    code {{ font-family: "KeymapDoc", monospace; font-size: 9.5pt; }}
  </style>
</head>
<body>
{html_body}
</body>
</html>
"""
    HTML(string=html, base_url=str(REPO_ROOT)).write_pdf(path)


def pdf_font_face_css() -> str:
    candidates = [
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJKjp-Regular.otf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
    ]
    for font_path in candidates:
        if font_path.exists():
            return (
                "@font-face { font-family: 'KeymapDoc'; "
                f"src: url('file://{font_path}'); }}"
            )
    raise SystemExit("Noto Sans CJK フォントが見つかりません。fonts-noto-cjk を入れてください。")


def markdown_to_html(md: str, linear_tables: bool = False) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("# "):
            out.append(f"<h1>{inline_md(line[2:])}</h1>")
        elif line.startswith("## "):
            out.append(f"<h2>{inline_md(line[3:])}</h2>")
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(linear_table_html(rows) if linear_tables else table_html(rows))
            continue
        elif line.startswith("- "):
            out.append("<ul>")
            while i < len(lines) and (lines[i].startswith("- ") or lines[i].startswith("  - ")):
                item = lines[i].lstrip()[2:]
                out.append(f"<li>{inline_md(item)}</li>")
                i += 1
            out.append("</ul>")
            continue
        elif line.strip() == "":
            pass
        else:
            out.append(f"<p>{inline_md(line)}</p>")
        i += 1
    return "\n".join(out)


def inline_md(text: str) -> str:
    text = html_escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text)
    return text


def linear_table_html(rows: list[str]) -> str:
    parsed = []
    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        parsed.append(cells)
    if len(parsed) >= 2 and all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) for c in parsed[1]):
        header, body = parsed[0], parsed[2:]
    else:
        header, body = None, parsed
    html = []
    for row in body:
        html.append('<div class="entry">')
        for index, cell in enumerate(row):
            label = header[index] if header and index < len(header) else f"列{index + 1}"
            html.append(f"<div>{inline_md(label)}: {inline_md(cell)}</div>")
        html.append("</div>")
    return "\n".join(html)


def table_html(rows: list[str]) -> str:
    parsed = []
    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        parsed.append(cells)
    if len(parsed) >= 2 and all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) for c in parsed[1]):
        header, body = parsed[0], parsed[2:]
    else:
        header, body = None, parsed
    html = ["<table>"]
    if header:
        html.append("<thead><tr>" + "".join(f"<th>{inline_md(c)}</th>" for c in header) + "</tr></thead>")
    html.append("<tbody>")
    for row in body:
        html.append("<tr>" + "".join(f"<td>{inline_md(c)}</td>" for c in row) + "</tr>")
    html.append("</tbody></table>")
    return "\n".join(html)


def write_manifest(path: Path, analysis: dict[str, Any]) -> None:
    payload = {
        "keymap_drawer": KEYMAP_DRAWER_VERSION,
        "weasyprint": WEASYPRINT_VERSION,
        "sources": {str(p.relative_to(REPO_ROOT)): sha256_file(p) for p in SOURCE_FILES},
        "layer_names": analysis["layer_names"],
        "key_count_keymap": analysis["key_count_keymap"],
        "key_count_dtsi": analysis["key_count_dtsi"],
        "json_key_count": analysis["json"]["key_count"],
        "json_usable_as_physical_layout": False,
        "json_reason": "キー数は一致するが座標が microball.dtsi と異なり、encoder の enabled も overlay と一致しない",
        "layout_corrections": analysis["layout_corrections"],
        "layout_correction_reason": (
            "dtsi の回転キーのうち、回転原点がキー左上から 1u より離れているものを、"
            "他の親指キーと同じくキー左上へ合わせて図だけ描画する。firmware の dtsi は変更しない"
        ),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def generated_files(root: Path) -> list[Path]:
    files = [
        root / "cheatsheet.md",
        root / "layers.md",
        root / "generated" / "keymap.yaml",
        root / "generated" / "combos.yaml",
        root / "generated" / "layers.svg",
        root / "generated" / "combos.svg",
        root / "generated" / "layers.pdf",
        root / "generated" / "combos.pdf",
        root / "generated" / "cheatsheet.pdf",
        root / "generated" / "manifest.json",
        root / "generated" / "microball-draw.dtsi",
    ]
    layer_dir = root / "generated" / "layers"
    if layer_dir.exists():
        files.extend(sorted(layer_dir.glob("*.svg")))
    return files


def pdf_text(path: Path) -> str:
    pdftotext = shutil.which("pdftotext")
    if not pdftotext:
        raise SystemExit("pdftotext が見つかりません。poppler-utils を入れてください。")
    # Layout extraction inserts spaces at wrap points. Those wraps change with the
    # font environment, so compare the full extracted text with whitespace removed.
    text = subprocess.check_output([pdftotext, str(path), "-"], text=True)
    return re.sub(r"\s+", "", text)


def check_against_committed() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_root = Path(tmp) / "keymap"
        generate(tmp_root)
        mismatches: list[str] = []
        for generated in generated_files(tmp_root):
            rel = generated.relative_to(tmp_root)
            committed = OUT_DIR / rel
            if not committed.exists():
                mismatches.append(f"missing committed file: docs/keymap/{rel}")
                continue
            # WeasyPrint の PDF は同じ入力でもフォント環境でバイト列が変わる。
            # 早見表 PDF は抽出テキストで鮮度を見る。
            if rel.as_posix() == "generated/cheatsheet.pdf":
                generated_text = pdf_text(generated)
                committed_text = pdf_text(committed)
                if generated_text != committed_text:
                    mismatches.append(f"stale: docs/keymap/{rel}")
                    limit = min(len(generated_text), len(committed_text))
                    index = next((i for i in range(limit) if generated_text[i] != committed_text[i]), limit)
                    mismatches.append(
                        "  cheatsheet.pdf text differs at "
                        f"{index}: generated={generated_text[index:index + 40]!r} "
                        f"committed={committed_text[index:index + 40]!r}"
                    )
                continue
            if generated.read_bytes() != committed.read_bytes():
                mismatches.append(f"stale: docs/keymap/{rel}")
        extra = []
        for committed in generated_files(OUT_DIR):
            rel = committed.relative_to(OUT_DIR)
            if not (tmp_root / rel).exists() and committed.exists():
                extra.append(f"unexpected committed file: docs/keymap/{rel}")
        if mismatches or extra:
            print("生成物が最新ではありません。python3 scripts/generate_keymap_docs.py を実行してください。")
            for item in mismatches + extra:
                print(f"  - {item}")
            return 1
        print("生成物は最新です。")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate microBall keymap diagrams and cheat sheet")
    parser.add_argument("--check", action="store_true", help="Fail if committed outputs are stale")
    args = parser.parse_args()
    os.chdir(REPO_ROOT)
    os.environ.setdefault("SOURCE_DATE_EPOCH", "0")
    if args.check:
        return check_against_committed()
    generate(OUT_DIR)
    print(f"generated docs under {OUT_DIR.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
