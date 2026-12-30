"""
bloom.py — 3D Procedural Text Rose Renderer (Dark Velvet Rose Edition)
Скульптурная 3D-роза из повторяющегося текста (PNG и плавный анимированный GIF) на NumPy + Pillow.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Палитры тёмной розы: глубокий обсидиановый бархат в тенях + сочный тёмный рубин/слива/серебро + лунный блик
THEMES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "obsidian": {
        "bg": (2, 1, 1),
        "deep": (12, 1, 2),           # угольно-чёрный с кровавым оттенком
        "shadow": (44, 2, 5),         # глухой тёмно-бордовый бархат
        "mid": (92, 5, 10),           # густой тёмно-красный
        "rim": (146, 11, 19),         # тёмно-алая грань (без розового)
        "highlight": (196, 36, 46),   # сдержанный алый блик (без высветления в белый)
        "stem": (36, 3, 6),           # тёмный стебель в полумраке
        "title": (176, 86, 94),
    },
    "midnight": {
        "bg": (3, 2, 7),
        "deep": (26, 8, 48),
        "shadow": (84, 22, 148),
        "mid": (150, 50, 224),
        "rim": (208, 118, 255),
        "highlight": (248, 236, 255),
        "stem": (62, 20, 106),
        "title": (222, 206, 246),
    },
    "silver": {
        "bg": (3, 3, 5),
        "deep": (26, 28, 36),
        "shadow": (70, 76, 92),
        "mid": (136, 146, 168),
        "rim": (208, 218, 238),
        "highlight": (252, 254, 255),
        "stem": (56, 62, 74),
        "title": (220, 226, 238),
    },
    "crimson": {
        "bg": (4, 2, 5),
        "deep": (52, 5, 32),
        "shadow": (148, 14, 82),
        "mid": (232, 36, 134),
        "rim": (255, 106, 190),
        "highlight": (255, 244, 252),
        "stem": (118, 16, 66),
        "title": (246, 218, 232),
    },
}


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def curl_fn(layer: int, bloom: float) -> float:
    return mix(0.20 + layer * 0.05, 0.48 + layer * 0.16, ease_out_cubic(bloom))


def load_mono_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\courbd.ttf",
        r"C:\Windows\Fonts\lucon.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def build_rose_geometry(bloom: float, yaw: float = 0.30, pitch: float = 1.44):
    """
    Классическая скульптурная 3D-роза из 4 концентрических ярусов (4 + 5 + 6 + 7 = 22 лепестка)
    с плавным отгибом кромок, чашеобразным объёмом и изящным стеблем.
    """
    e = ease_out_cubic(bloom)

    # (layer_idx, count, length, width_ratio, r_base, z_base, phase_offset)
    layer_specs = [
        (0, 4, 0.50, 0.74, 0.04,  0.40, 0.18),   # тугая спиральная сердцевина
        (1, 5, 0.78, 0.76, 0.10,  0.26, 0.80),   # внутреннее кольцо
        (2, 6, 1.08, 0.74, 0.18,  0.10, 0.38),   # пышный средний ярус
        (3, 7, 1.32, 0.70, 0.25, -0.08, 0.92),   # широкие внешние лепестки
    ]

    # Очень плотный сэмплинг — сплошные бархатные лепестки без единой дырки
    u_lin = np.linspace(0.05, 0.996, 68, dtype=np.float32)
    v_lin = np.linspace(-0.996, 0.996, 62, dtype=np.float32)
    U, V = np.meshgrid(u_lin, v_lin, indexing="ij")
    v2 = V * V
    sin_u = np.maximum(0.0, np.sin(math.pi * (U ** 0.78)))

    pts_list = []
    nrm_list = []
    u_list = []
    v_list = []
    pid_list = []
    layer_list = []
    kind_list = []

    pid = 1

    for layer, count, length, w_ratio, r_base, z_base, phase_off in layer_specs:
        tilt = mix(0.06 + layer * 0.06, 0.28 + layer * 0.27, e)
        c_val = curl_fn(layer, bloom)

        width = (length * w_ratio) * (sin_u ** 0.72)
        cup = (0.22 - 0.02 * layer) * length * (1.0 - v2) * (U ** 0.65)
        lip = 0.24 * c_val * length * (U ** 2.6) * (1.0 - 0.35 * v2)
        ruffle = 0.030 * length * (U ** 2.2) * np.cos(V * math.pi * 1.5)

        a = tilt + c_val * (U * U)
        s = U * length
        rad = mix(r_base * 0.4, r_base, e) + s * np.sin(a) - cup * np.cos(a) + lip * np.cos(a * 0.5)
        height = z_base + s * np.cos(a) + cup * np.sin(a) - lip * np.sin(a * 0.65) + ruffle

        arc = (V * width) / (np.maximum(0.28, rad) + 0.34)
        spiral = (0.38 * (1.0 - layer * 0.22)) * (U ** 1.15)
        ca, sa = np.cos(arc + spiral), np.sin(arc + spiral)
        lx = rad * ca
        ly = rad * sa
        lz = height + 0.04 * length * V * (U ** 1.2) * (1.0 - layer * 0.2)

        du_x, du_y, du_z = np.gradient(lx, axis=0), np.gradient(ly, axis=0), np.gradient(lz, axis=0)
        dv_x, dv_y, dv_z = np.gradient(lx, axis=1), np.gradient(ly, axis=1), np.gradient(lz, axis=1)
        nx0 = du_y * dv_z - du_z * dv_y
        ny0 = du_z * dv_x - du_x * dv_z
        nz0 = du_x * dv_y - du_y * dv_x
        nlen = np.sqrt(nx0 * nx0 + ny0 * ny0 + nz0 * nz0) + 1e-6
        nx0 /= nlen
        ny0 /= nlen
        nz0 /= nlen

        for k in range(count):
            phi = k * (2.0 * math.pi / count) + phase_off + 0.05 * math.sin(k * 1.9 + layer)
            cp, sp = math.cos(phi), math.sin(phi)
            z_jit = 0.045 * (k / count - 0.5)

            x = lx * cp - ly * sp
            y = lx * sp + ly * cp
            z = lz + z_jit

            nx = nx0 * cp - ny0 * sp
            ny = nx0 * sp + ny0 * cp
            nz = nz0

            n_pts = U.size
            pts_list.append(np.stack([x, y, z], axis=-1).reshape(-1, 3))
            nrm_list.append(np.stack([nx, ny, nz], axis=-1).reshape(-1, 3))
            u_list.append(U.reshape(-1))
            v_list.append(np.abs(V).reshape(-1))
            pid_list.append(np.full(n_pts, pid, dtype=np.int32))
            layer_list.append(np.full(n_pts, layer / 3.0, dtype=np.float32))
            kind_list.append(np.zeros(n_pts, dtype=np.int8))
            pid += 1

    # Аккуратная тёмная ножка-стебель строго вниз-влево под цветком (как на референсе)
    s_u = np.linspace(0.0, 1.0, 56, dtype=np.float32)
    s_a = np.linspace(0.0, 2.0 * math.pi, 24, dtype=np.float32)
    SU, SA = np.meshgrid(s_u, s_a, indexing="ij")
    stem_r = 0.115 * (1.0 - 0.14 * SU)
    bx = -0.18 - 0.06 * SU + 0.025 * np.sin(SU * 2.5)
    by = -1.05 - 0.65 * SU
    sx = bx + stem_r * np.cos(SA)
    sy = by + stem_r * np.sin(SA) * 0.45
    sz = -0.45 - SU * 0.35

    n_stem = SU.size
    pts_list.append(np.stack([sx, sy, sz], axis=-1).reshape(-1, 3))
    nrm_list.append(np.stack([np.cos(SA), np.sin(SA), np.full_like(SA, 0.55)], axis=-1).reshape(-1, 3))
    u_list.append((1.0 - SU * 0.45).reshape(-1))
    v_list.append(np.zeros(n_stem, dtype=np.float32))
    pid_list.append(np.full(n_stem, 999, dtype=np.int32))
    layer_list.append(np.full(n_stem, 0.5, dtype=np.float32))
    kind_list.append(np.ones(n_stem, dtype=np.int8))

    pts = np.concatenate(pts_list, axis=0)
    nrm = np.concatenate(nrm_list, axis=0)
    u_arr = np.concatenate(u_list, axis=0)
    v_arr = np.concatenate(v_list, axis=0)
    pid_arr = np.concatenate(pid_list, axis=0)
    layer_arr = np.concatenate(layer_list, axis=0)
    kind_arr = np.concatenate(kind_list, axis=0)

    cy, sy_ = math.cos(yaw), math.sin(yaw)
    x1 = pts[:, 0] * cy - pts[:, 1] * sy_
    y1 = pts[:, 0] * sy_ + pts[:, 1] * cy
    z1 = pts[:, 2]

    nx1 = nrm[:, 0] * cy - nrm[:, 1] * sy_
    ny1 = nrm[:, 0] * sy_ + nrm[:, 1] * cy
    nz1 = nrm[:, 2]

    cp_, sp_ = math.cos(pitch), math.sin(pitch)
    sx_out = x1
    sy_out = z1 * cp_ + y1 * sp_
    sz_depth = -y1 * cp_ + z1 * sp_

    snx_out = nx1
    sny_out = nz1 * cp_ + ny1 * sp_
    snz_out = -ny1 * cp_ + nz1 * sp_

    return (
        np.stack([sx_out, sy_out, sz_depth], axis=-1),
        np.stack([snx_out, sny_out, snz_out], axis=-1),
        u_arr,
        v_arr,
        pid_arr,
        layer_arr,
        kind_arr,
    )


def render_frame(
    phrase: str = "для•тебя",
    title: str = "для тебя:",
    theme_name: str = "obsidian",
    bloom: float = 1.0,
    yaw: float = 0.28,
    pitch: float = 1.44,
    width: int = 800,
    height: int = 960,
    cols: int = 96,
    rows: int = 78,
    font: ImageFont.FreeTypeFont | None = None,
    title_font: ImageFont.FreeTypeFont | None = None,
) -> Image.Image:
    theme = THEMES.get(theme_name, THEMES["obsidian"])
    bg_col = theme["bg"]

    clean_phrase = phrase.strip().replace(" ", "•")
    if not clean_phrase:
        clean_phrase = "для•тебя"
    if not clean_phrase.endswith("•"):
        clean_phrase += "•"

    pts, nrm, u_arr, v_arr, pid_arr, layer_arr, kind_arr = build_rose_geometry(
        bloom=bloom, yaw=yaw, pitch=pitch
    )

    cam_dist = 4.65
    z_cam = cam_dist - pts[:, 2]
    fov = 2.65
    px = pts[:, 0] * (fov / z_cam)
    py = pts[:, 1] * (fov / z_cam)

    scale_x = cols * 0.41
    scale_y = rows * 0.37
    gx = np.floor(px * scale_x + cols * 0.5).astype(np.int32)
    gy = np.floor(-py * scale_y + rows * 0.48).astype(np.int32)

    valid = (gx >= 0) & (gx < cols) & (gy >= 0) & (gy < rows)
    gx, gy = gx[valid], gy[valid]
    z_val = pts[valid, 2]
    nv = nrm[valid]
    uv = u_arr[valid]
    vv = v_arr[valid]
    pidv = pid_arr[valid]
    layv = layer_arr[valid]
    kindv = kind_arr[valid]

    # Ключевой свет спереди-справа-сверху + мягкий заполняющий свет снизу-слева (для ровного объёма всей розы)
    l1 = np.array([0.45, 0.70, 0.55], dtype=np.float32)
    l1 /= np.linalg.norm(l1)
    l2 = np.array([-0.42, -0.45, 0.78], dtype=np.float32)
    l2 /= np.linalg.norm(l2)

    facing = np.where(nv[:, 2:3] < 0, -1.0, 1.0)
    nv_f = nv * facing

    ndotl1 = np.clip(nv_f @ l1, 0.0, 1.0)
    ndotl2 = np.clip(nv_f @ l2, 0.0, 1.0)

    half_v = l1 + np.array([0.0, 0.0, 1.0], dtype=np.float32)
    half_v /= np.linalg.norm(half_v)
    spec = (np.clip(nv_f @ half_v, 0.0, 1.0) ** 5.0) * 0.72

    # Градиент от глубокого чёрного бархата у корня (u->0) к сияющей дуге лепестка (u~0.75..0.98)
    u_grad = np.clip((uv - 0.12) / 0.88, 0.0, 1.0) ** 1.38
    crest = np.exp(-((uv - 0.82) / 0.30) ** 2) * (1.0 - 0.20 * (vv ** 2))
    rim = ((1.0 - np.clip(np.abs(nv_f[:, 2]), 0.0, 1.0)) ** 1.7) * (0.32 + 0.68 * uv)

    layer_mod = 1.12 - 0.18 * layv

    intensity = np.clip(
        ((0.10 + 0.64 * ndotl1 + 0.42 * ndotl2) * u_grad
         + 0.48 * crest * (0.45 + 0.55 * ndotl1)
         + 0.28 * rim * u_grad
         + 0.54 * spec * u_grad) * layer_mod,
        0.0,
        1.28,
    )

    stem_int = np.clip((0.26 + 0.52 * ndotl1 + 0.28 * ndotl2) * (0.45 + 0.55 * uv), 0.20, 0.78)
    intensity = np.where(kindv == 1, stem_int, intensity)

    # Z-буфер
    order = np.argsort(z_val)
    cell_int = np.full((rows, cols), -1.0, dtype=np.float32)
    cell_z = np.full((rows, cols), -1e9, dtype=np.float32)
    cell_pid = np.zeros((rows, cols), dtype=np.int32)
    cell_kind = np.zeros((rows, cols), dtype=np.int8)

    gy_o, gx_o = gy[order], gx[order]
    cell_int[gy_o, gx_o] = intensity[order]
    cell_z[gy_o, gx_o] = z_val[order]
    cell_pid[gy_o, gx_o] = pidv[order]
    cell_kind[gy_o, gx_o] = kindv[order]

    # Бархатная тень в местах перекрытия лепестков — создаёт чёткие тёмные карманы между ярусами!
    crease = np.ones((rows, cols), dtype=np.float32)
    for dy_s, dx_s in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        r_src = slice(max(0, -dy_s), rows - max(0, dy_s))
        c_src = slice(max(0, -dx_s), cols - max(0, dx_s))
        r_dst = slice(max(0, dy_s), rows - max(0, -dy_s))
        c_dst = slice(max(0, dx_s), cols - max(0, -dx_s))

        diff_pid = (cell_pid[r_dst, c_dst] != cell_pid[r_src, c_src]) & (cell_pid[r_src, c_src] > 0) & (cell_pid[r_dst, c_dst] > 0)
        dz = cell_z[r_src, c_src] - cell_z[r_dst, c_dst]
        crease[r_dst, c_dst] *= np.where(diff_pid & (dz > 0.04) & (cell_kind[r_dst, c_dst] == 0), 0.24, 1.0)

    for dy_s, dx_s in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (-1, 1), (1, -1), (1, 1)):
        r_src = slice(max(0, -dy_s), rows - max(0, dy_s))
        c_src = slice(max(0, -dx_s), cols - max(0, dx_s))
        r_dst = slice(max(0, dy_s), rows - max(0, -dy_s))
        c_dst = slice(max(0, dx_s), cols - max(0, -dx_s))

        diff_pid = (cell_pid[r_dst, c_dst] != cell_pid[r_src, c_src]) & (cell_pid[r_src, c_src] > 0) & (cell_pid[r_dst, c_dst] > 0)
        dz = cell_z[r_src, c_src] - cell_z[r_dst, c_dst]
        crease[r_dst, c_dst] *= np.where(diff_pid & (dz > 0.06) & (cell_kind[r_dst, c_dst] == 0), 0.60, 1.0)

    cell_int = np.where(cell_int >= 0.0, cell_int * crease, -1.0)
    cell_int = np.where((cell_kind == 0) & (cell_int < 0.075), -1.0, cell_int)

    base_img = Image.new("RGB", (width, height), bg_col)
    glow_img = Image.new("RGB", (width, height), (0, 0, 0))
    draw_base = ImageDraw.Draw(base_img)
    draw_glow = ImageDraw.Draw(glow_img)

    if font is None:
        font = load_mono_font(max(9, int(width / cols * 1.24)))
    if title_font is None:
        title_font = load_mono_font(max(18, int(width * 0.036)))

    pad_x = int(width * 0.045)
    pad_top = int(height * 0.115)
    usable_w = width - 2 * pad_x
    usable_h = height - pad_top - int(height * 0.045)
    dx = usable_w / cols
    dy = usable_h / rows

    deep = np.array(theme["deep"], dtype=np.float32)
    sh = np.array(theme["shadow"], dtype=np.float32)
    md = np.array(theme["mid"], dtype=np.float32)
    rm = np.array(theme["rim"], dtype=np.float32)
    hi = np.array(theme["highlight"], dtype=np.float32)
    st = np.array(theme["stem"], dtype=np.float32)

    n_chars = len(clean_phrase)

    for r in range(rows):
        y_px = pad_top + r * dy
        row_offset = (r * 3) % n_chars
        for c in range(cols):
            val = float(cell_int[r, c])
            if val < 0.0:
                continue

            ch = clean_phrase[(c + row_offset) % n_chars]
            x_px = pad_x + c * dx

            if cell_kind[r, c] == 1:
                k = min(1.0, max(0.22, val))
                col_arr = deep * 0.30 + st * (k * 1.55)
                col = tuple(int(min(255, max(0, v))) for v in col_arr)
                draw_base.text((x_px, y_px), ch, fill=col, font=font)
                if k > 0.35:
                    g_col = tuple(int(min(255, v * 0.52)) for v in col_arr)
                    draw_glow.text((x_px, y_px), ch, fill=g_col, font=font)
                continue

            t = min(1.0, max(0.0, (val - 0.06) / 1.08))
            if theme_name == "obsidian":
                t = t ** 1.32  # глубокий чёрно-красный бархат без засветов
            if t < 0.24:
                u = t / 0.24
                col_arr = deep * (1.0 - u) + sh * u
            elif t < 0.52:
                u = (t - 0.24) / 0.28
                col_arr = sh * (1.0 - u) + md * u
            elif t < 0.78:
                u = (t - 0.52) / 0.26
                col_arr = md * (1.0 - u) + rm * u
            else:
                u = (t - 0.78) / 0.22
                col_arr = rm * (1.0 - u) + hi * u

            col = tuple(int(min(255, max(0, v))) for v in col_arr)
            draw_base.text((x_px, y_px), ch, fill=col, font=font)

            if t > 0.22:
                g_strength = min(1.0, ((t - 0.18) / 0.82) ** 1.25)
                g_col = tuple(int(min(255, v * g_strength)) for v in col_arr)
                draw_glow.text((x_px, y_px), ch, fill=g_col, font=font)

    if title:
        bbox = draw_base.textbbox((0, 0), title, font=title_font)
        tw = bbox[2] - bbox[0]
        tx = (width - tw) / 2
        ty = height * 0.042
        draw_base.text((tx, ty), title, fill=theme["title"], font=title_font)
        draw_glow.text((tx, ty), title, fill=theme["rim"], font=title_font)

    glow_tight = glow_img.filter(ImageFilter.GaussianBlur(radius=4.0))
    glow_wide = glow_img.filter(ImageFilter.GaussianBlur(radius=15.0))

    base_np = np.asarray(base_img, dtype=np.float32)
    gt_np = np.asarray(glow_tight, dtype=np.float32)
    gw_np = np.asarray(glow_wide, dtype=np.float32)

    g1, g2 = (0.56, 0.40) if theme_name == "obsidian" else (1.02, 0.82)
    out_np = np.clip(base_np + gt_np * g1 + gw_np * g2, 0, 255).astype(np.uint8)
    return Image.fromarray(out_np)


def render_gif(
    output_path: str | Path,
    phrase: str = "для•тебя",
    title: str = "для тебя:",
    theme_name: str = "obsidian",
    frames_count: int = 36,
    width: int = 580,
    height: int = 700,
    fps: int = 16,
) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cols, rows = 84, 70
    font = load_mono_font(max(8, int(width / cols * 1.24)))
    title_font = load_mono_font(max(15, int(width * 0.036)))

    frames: List[Image.Image] = []
    for i in range(frames_count):
        t = i / (frames_count - 1)
        if t < 0.70:
            bloom = ease_out_cubic(t / 0.70)
        else:
            phase = (t - 0.70) / 0.30
            bloom = 0.96 + 0.04 * math.cos(phase * math.pi * 2.0)

        yaw = 0.12 + t * 0.65
        pitch = 1.22 + 0.22 * ease_out_cubic(min(1.0, t * 1.25))
        img = render_frame(
            phrase=phrase,
            title=title,
            theme_name=theme_name,
            bloom=bloom,
            yaw=yaw,
            pitch=pitch,
            width=width,
            height=height,
            cols=cols,
            rows=rows,
            font=font,
            title_font=title_font,
        )
        frames.append(img.quantize(colors=128, method=Image.MEDIANCUT))

    duration_ms = int(1000 / fps)
    durations = [duration_ms] * len(frames)
    durations[-1] = 1200

    frames[0].save(
        output_path,
        save_all=True,
        append_images=frames[1:],
        optimize=True,
        duration=durations,
        loop=0,
    )
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Dark 3D Text Rose Renderer")
    parser.add_argument("--phrase", default="для•тебя", help="Текст, из которого сложена роза")
    parser.add_argument("--title", default="для тебя:", help="Подпись сверху")
    parser.add_argument("--theme", default="obsidian", choices=list(THEMES.keys()))
    parser.add_argument("--out-png", default="", help="Сохранить PNG кадр")
    parser.add_argument("--out-gif", default="", help="Сохранить GIF анимацию")
    args = parser.parse_args()

    if args.out_png:
        img = render_frame(phrase=args.phrase, title=args.title, theme_name=args.theme, bloom=1.0)
        Path(args.out_png).parent.mkdir(parents=True, exist_ok=True)
        img.save(args.out_png)
        print(f"Saved PNG: {args.out_png}")

    if args.out_gif:
        out = render_gif(args.out_gif, phrase=args.phrase, title=args.title, theme_name=args.theme)
        print(f"Saved GIF: {out}")


if __name__ == "__main__":
    main()
