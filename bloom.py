"""
bloom.py — 3D Procedural Text Rose Renderer (True 3D Goblet Rose — Dark Velvet Edition)
Честная 3D-геометрия бокала розы (красиво смотрится сверху, в 3/4 и сбоку!) из повторяющегося текста.
Рендерит PNG и плавный анимированный GIF на NumPy + Pillow.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Палитры тёмной розы (по умолчанию obsidian — глубокий чёрно-красный бархат)
THEMES: Dict[str, Dict[str, Tuple[int, int, int]]] = {
    "obsidian": {
        "bg": (2, 1, 1),
        "deep": (20, 2, 4),           # глубокий чёрно-бордовый (виден в тени, не пропадает в дыру)
        "shadow": (52, 3, 6),         # глухой тёмно-бордовый бархат
        "mid": (102, 6, 11),          # густой тёмно-красный
        "rim": (158, 12, 21),         # тёмно-алая грань (без розового)
        "highlight": (204, 36, 46),   # сдержанный алый блик
        "stem": (36, 66, 38),         # глубокий тёмно-изумрудный стебель и чашелистики
        "title": (176, 86, 94),
    },
    "midnight": {
        "bg": (3, 2, 7),
        "deep": (22, 7, 42),
        "shadow": (74, 20, 134),
        "mid": (140, 46, 212),
        "rim": (202, 112, 255),
        "highlight": (244, 230, 255),
        "stem": (28, 52, 54),
        "title": (218, 200, 242),
    },
    "silver": {
        "bg": (3, 3, 5),
        "deep": (22, 24, 32),
        "shadow": (64, 70, 84),
        "mid": (128, 138, 158),
        "rim": (200, 210, 230),
        "highlight": (250, 252, 255),
        "stem": (44, 52, 56),
        "title": (216, 222, 234),
    },
    "crimson": {
        "bg": (4, 2, 5),
        "deep": (44, 4, 26),
        "shadow": (132, 12, 72),
        "mid": (218, 30, 122),
        "rim": (255, 98, 182),
        "highlight": (255, 240, 250),
        "stem": (32, 72, 46),
        "title": (244, 214, 228),
    },
}


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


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


def build_rose_geometry(bloom: float, yaw: float = 0.28, pitch: float = 1.15):
    """
    Настоящая 3D-форма бокала розы:
    - Все 4 яруса лепестков растут вверх из общего цветоложа (z=0), образуя чашу-бокал!
    - Никакого провисания вниз как у зонтика — максимальный отгиб кромки остаётся чашевидным.
    - Под бутоном: цветоложе, 5 чашелистиков и вертикальный изогнутый стебель с 2 листьями по оси -Z.
    Смотрится как настоящая роза сверху, в 3/4 и строго сбоку!
    """
    e = ease_out_cubic(bloom)

    # 4 концентрических яруса: внутренний бутон возвышается куполом НАД внешними лепестками —
    # как у настоящей розы в профиль (сбоку) и пышной спиральной розеткой сверху!
    # (layer, count, height_h, max_r_open, half_arc_rad, tip_out_curl, r_base, z_base, phase_off)
    layer_specs = [
        (0, 4, 1.34, 0.34, 1.16, 0.06, 0.04,  0.04, 0.20),  # высокий купол-сердцевина
        (1, 5, 1.24, 0.60, 1.04, 0.14, 0.08,  0.02, 0.82),  # внутренний бокал
        (2, 6, 1.12, 0.86, 0.92, 0.22, 0.12, -0.01, 0.36),  # средний ряд
        (3, 7, 0.98, 1.08, 0.84, 0.28, 0.16, -0.04, 0.92),  # нижние раскрытые лепестки
    ]

    u_lin = np.linspace(0.03, 0.996, 62, dtype=np.float32)
    v_lin = np.linspace(-0.996, 0.996, 56, dtype=np.float32)
    U, V = np.meshgrid(u_lin, v_lin, indexing="ij")
    v2 = V * V
    # Широкий округлый профиль лепестка: узкий в цветоложе, широкий вверху (u ~ 0.65..0.90)
    w_shape = np.maximum(0.0, np.sin(math.pi * (U ** 0.72))) ** 0.58

    pts_list = []
    nrm_list = []
    u_list = []
    v_list = []
    pid_list = []
    layer_list = []
    kind_list = []  # 0 = petal, 1 = stem/sepal/leaf

    pid = 1

    for layer, count, h_max, r_open, half_arc, tip_curl, r_base, z_base, phase_off in layer_specs:
        # При bloom=0 — тугой закрытый бутон-бокал; при bloom=1 — пышно раскрытая роза
        r_target = mix(r_base + 0.16 + layer * 0.09, r_open, e)
        curl_now = mix(0.03, tip_curl, e)

        # Профиль радиуса бокала: округлая пузатая чаша внизу (sin(pi/2 * u)^0.70) + отворот верхнего края
        belly = np.sin((math.pi * 0.5) * (U ** 0.72))
        radial_base = r_base + (r_target - r_base) * (belly ** 0.95)
        out_flare = curl_now * (U ** 3.0) * (1.0 - 0.50 * v2)
        cup_in = -0.08 * (0.4 + 0.6 * (layer / 3.0)) * v2 * (U ** 0.75)
        rad = np.maximum(0.02, radial_base + out_flare + cup_in)

        # Профиль высоты (классический бокал розы — плавный подъём от самого основания цветоложа!)
        h_rise = h_max * np.sin((math.pi * 0.52) * (U ** 0.88))
        edge_drop = -0.14 * curl_now * (U ** 4.0) * (1.0 - 0.45 * v2)
        side_round = -0.12 * h_max * (v2 ** 1.45) * (U ** 1.05)
        ruffle = 0.020 * (U ** 2.5) * np.cos(V * math.pi * 2.0)
        height = z_base + h_rise + edge_drop + side_round + ruffle

        # Обхват по углу вокруг оси Z + спиральная закрутка к центру
        arc_ang = V * half_arc * w_shape
        spiral = (0.42 * (1.0 - layer * 0.24)) * (U ** 1.15)
        ca, sa = np.cos(arc_ang + spiral), np.sin(arc_ang + spiral)
        lx = rad * ca
        ly = rad * sa
        lz = height + 0.025 * V * (U ** 1.2) * (1.0 - layer * 0.2)

        # Точные нормали поверхности (dP/du x dP/dv)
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
            # Небольшое черепичное смещение радиуса и высоты, чтобы лепестки одного слоя красиво накладывались
            r_scale = 1.0 + 0.035 * ((k / count) - 0.5)
            z_jit = 0.03 * math.sin(k * 2.1 + layer)

            x = (lx * cp - ly * sp) * r_scale
            y = (lx * sp + ly * cp) * r_scale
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

    # --- Цветоложе (округлая зелёная чашечка у основания бутона, z: -0.26..+0.04) ---
    cu = np.linspace(0.0, 1.0, 22, dtype=np.float32)
    ca_lin = np.linspace(0.0, 2.0 * math.pi, 26, dtype=np.float32)
    CU, CA = np.meshgrid(cu, ca_lin, indexing="ij")
    calyx_r = 0.085 + 0.16 * np.sin(math.pi * (CU ** 0.75))
    cx = calyx_r * np.cos(CA)
    cy_ = calyx_r * np.sin(CA)
    cz = -0.24 + 0.28 * CU
    pts_list.append(np.stack([cx, cy_, cz], axis=-1).reshape(-1, 3))
    nrm_list.append(np.stack([np.cos(CA), np.sin(CA), np.full_like(CA, -0.2)], axis=-1).reshape(-1, 3))
    u_list.append((0.4 + 0.6 * CU).reshape(-1))
    v_list.append(np.zeros(CU.size, dtype=np.float32))
    pid_list.append(np.full(CU.size, 990, dtype=np.int32))
    layer_list.append(np.full(CU.size, 0.5, dtype=np.float32))
    kind_list.append(np.ones(CU.size, dtype=np.int8))

    # --- 5 чашелистиков под бутоном (делают силуэт сбоку моментально узнаваемым!) ---
    su_sep = np.linspace(0.05, 1.0, 22, dtype=np.float32)
    sv_sep = np.linspace(-1.0, 1.0, 12, dtype=np.float32)
    PU, PV = np.meshgrid(su_sep, sv_sep, indexing="ij")
    for s_idx in range(5):
        phi = s_idx * (2.0 * math.pi / 5.0) + 0.4
        cp, sp = math.cos(phi), math.sin(phi)
        sw = 0.17 * (1.0 - PU * 0.92) * (np.maximum(0.0, np.sin(math.pi * PU)) ** 0.45)
        sr = 0.14 + PU * mix(0.28, 0.62, e)
        sh = -0.05 + 0.24 * PU * (1.0 - 0.85 * e) - 0.36 * (PU ** 2.2) * e
        st = PV * sw
        px = sr * cp - st * sp
        py = sr * sp + st * cp
        pz = sh
        pts_list.append(np.stack([px, py, pz], axis=-1).reshape(-1, 3))
        nrm_list.append(np.tile(np.array([cp * 0.45, sp * 0.45, -0.75], dtype=np.float32), (PU.size, 1)))
        u_list.append((0.45 + 0.55 * PU).reshape(-1))
        v_list.append(np.abs(PV).reshape(-1))
        pid_list.append(np.full(PU.size, 991 + s_idx, dtype=np.int32))
        layer_list.append(np.full(PU.size, 0.5, dtype=np.float32))
        kind_list.append(np.ones(PU.size, dtype=np.int8))

    # --- Честный вертикальный стебель строго по оси -Z ---
    s_u = np.linspace(0.0, 1.0, 56, dtype=np.float32)
    s_a = np.linspace(0.0, 2.0 * math.pi, 22, dtype=np.float32)
    SU, SA = np.meshgrid(s_u, s_a, indexing="ij")
    stem_r = 0.082 * (1.0 - 0.15 * SU)
    bx = 0.07 * np.sin(SU * 2.5)
    by = -0.06 * SU
    sx = bx + stem_r * np.cos(SA)
    sy = by + stem_r * np.sin(SA)
    sz = -0.22 - SU * 1.45

    n_stem = SU.size
    pts_list.append(np.stack([sx, sy, sz], axis=-1).reshape(-1, 3))
    nrm_list.append(np.stack([np.cos(SA), np.sin(SA), np.zeros_like(SA)], axis=-1).reshape(-1, 3))
    u_list.append((1.0 - SU * 0.45).reshape(-1))
    v_list.append(np.zeros(n_stem, dtype=np.float32))
    pid_list.append(np.full(n_stem, 998, dtype=np.int32))
    layer_list.append(np.full(n_stem, 0.5, dtype=np.float32))
    kind_list.append(np.ones(n_stem, dtype=np.int8))

    # --- 2 аккуратных листа на стебле (с разных сторон, отлично смотрятся сбоку и в 3/4!) ---
    lu = np.linspace(0.04, 1.0, 26, dtype=np.float32)
    lv = np.linspace(-1.0, 1.0, 16, dtype=np.float32)
    LU, LV = np.meshgrid(lu, lv, indexing="ij")
    leaf_w = 0.24 * (np.maximum(0.0, np.sin(math.pi * (LU ** 0.72))) ** 0.65)
    for l_i, (l_phi, z_attach, l_len) in enumerate([(0.35, -0.78, 0.72), (3.45, -1.08, 0.64)]):
        cp, sp = math.cos(l_phi), math.sin(l_phi)
        lr = 0.08 + LU * l_len
        lh = z_attach + 0.16 * LU - 0.22 * (LU ** 2.2) + 0.04 * (LV ** 2)
        lt = LV * leaf_w
        lx_ = lr * cp - lt * sp
        ly_ = lr * sp + lt * cp
        lz_ = lh
        pts_list.append(np.stack([lx_, ly_, lz_], axis=-1).reshape(-1, 3))
        nrm_list.append(np.tile(np.array([cp * 0.25, sp * 0.25, 0.92], dtype=np.float32), (LU.size, 1)))
        u_list.append((0.35 + 0.65 * LU).reshape(-1))
        v_list.append(np.abs(LV).reshape(-1))
        pid_list.append(np.full(LU.size, 999 + l_i, dtype=np.int32))
        layer_list.append(np.full(LU.size, 0.5, dtype=np.float32))
        kind_list.append(np.ones(LU.size, dtype=np.int8))

    pts = np.concatenate(pts_list, axis=0)
    nrm = np.concatenate(nrm_list, axis=0)
    u_arr = np.concatenate(u_list, axis=0)
    v_arr = np.concatenate(v_list, axis=0)
    pid_arr = np.concatenate(pid_list, axis=0)
    layer_arr = np.concatenate(layer_list, axis=0)
    kind_arr = np.concatenate(kind_list, axis=0)

    # Смещаем центр вращения в середину бутона (z ~ 0.35), чтобы роза крутилась красиво по центру кадра!
    pts[:, 2] -= 0.32

    # Поворот вокруг оси Z (yaw)
    cy, sy_ = math.cos(yaw), math.sin(yaw)
    x1 = pts[:, 0] * cy - pts[:, 1] * sy_
    y1 = pts[:, 0] * sy_ + pts[:, 1] * cy
    z1 = pts[:, 2]

    nx1 = nrm[:, 0] * cy - nrm[:, 1] * sy_
    ny1 = nrm[:, 0] * sy_ + nrm[:, 1] * cy
    nz1 = nrm[:, 2]

    # Наклон камеры (pitch = 0 -> строго сбоку; pitch = pi/2 -> строго сверху)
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
    pitch: float = 1.12,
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

    cam_dist = 4.85
    z_cam = cam_dist - pts[:, 2]
    fov = 2.75
    px = pts[:, 0] * (fov / z_cam)
    py = pts[:, 1] * (fov / z_cam)

    scale_x = cols * 0.42
    scale_y = rows * 0.37
    # Смещаем вертикальный центр чуть выше, когда смотрим сбоку (чтобы влез стебель)
    y_center = rows * (0.42 + 0.08 * math.sin(pitch))
    gx = np.floor(px * scale_x + cols * 0.5).astype(np.int32)
    gy = np.floor(-py * scale_y + y_center).astype(np.int32)

    valid = (gx >= 0) & (gx < cols) & (gy >= 0) & (gy < rows)
    gx, gy = gx[valid], gy[valid]
    z_val = pts[valid, 2]
    nv = nrm[valid]
    uv = u_arr[valid]
    vv = v_arr[valid]
    pidv = pid_arr[valid]
    layv = layer_arr[valid]
    kindv = kind_arr[valid]

    l1 = np.array([0.45, 0.60, 0.66], dtype=np.float32)
    l1 /= np.linalg.norm(l1)
    l2 = np.array([-0.42, -0.25, 0.87], dtype=np.float32)
    l2 /= np.linalg.norm(l2)

    facing = np.where(nv[:, 2:3] < 0, -1.0, 1.0)
    nv_f = nv * facing

    ndotl1 = np.clip(nv_f @ l1, 0.0, 1.0)
    ndotl2 = np.clip(nv_f @ l2, 0.0, 1.0)

    half_v = l1 + np.array([0.0, 0.0, 1.0], dtype=np.float32)
    half_v /= np.linalg.norm(half_v)
    spec = (np.clip(nv_f @ half_v, 0.0, 1.0) ** 5.5) * 0.65

    # При взгляде сбоку (sin(pitch)->0) весь бокал розы хорошо освещён и читается снизу доверху;
    # при взгляде сверху (sin(pitch)->1) сохраняются глубокие бархатные тени у корня лепестков!
    top_factor = math.sin(max(0.0, pitch))
    side_factor = 1.0 - top_factor
    u_floor = mix(0.62, 0.16, top_factor)
    u_grad = u_floor + (1.0 - u_floor) * (uv ** 1.22)
    crest = np.exp(-((uv - 0.84) / 0.30) ** 2) * (1.0 - 0.18 * (vv ** 2))
    rim = ((1.0 - np.clip(np.abs(nv_f[:, 2]), 0.0, 1.0)) ** 1.65) * (0.35 + 0.65 * uv)
    layer_mod = 1.08 - 0.08 * layv

    intensity = np.clip(
        ((0.22 + 0.18 * side_factor + 0.58 * ndotl1 + 0.44 * ndotl2) * u_grad
         + 0.42 * crest * (0.45 + 0.55 * ndotl1)
         + 0.28 * rim * u_grad
         + 0.46 * spec * u_grad) * layer_mod,
        0.16,
        1.28,
    )

    stem_int = np.clip((0.32 + 0.50 * ndotl1 + 0.30 * ndotl2) * (0.50 + 0.50 * uv), 0.28, 0.90)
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

    # Бархатная тень в швах между перекрывающимися лепестками (сохраняет цельность бокала без дыр!)
    crease = np.ones((rows, cols), dtype=np.float32)
    for dy_s, dx_s in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        r_src = slice(max(0, -dy_s), rows - max(0, dy_s))
        c_src = slice(max(0, -dx_s), cols - max(0, dx_s))
        r_dst = slice(max(0, dy_s), rows - max(0, -dy_s))
        c_dst = slice(max(0, dx_s), cols - max(0, -dx_s))

        diff_pid = (cell_pid[r_dst, c_dst] != cell_pid[r_src, c_src]) & (cell_pid[r_src, c_src] > 0) & (cell_pid[r_dst, c_dst] > 0)
        dz = cell_z[r_src, c_src] - cell_z[r_dst, c_dst]
        crease[r_dst, c_dst] *= np.where(diff_pid & (dz > 0.045) & (cell_kind[r_dst, c_dst] == 0), 0.34, 1.0)

    cell_int = np.where(cell_int >= 0.0, cell_int * crease, -1.0)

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
                col_arr = st * (0.45 + k * 1.15)
                col = tuple(int(min(255, max(0, v))) for v in col_arr)
                draw_base.text((x_px, y_px), ch, fill=col, font=font)
                if k > 0.45:
                    g_col = tuple(int(min(255, v * 0.35)) for v in col_arr)
                    draw_glow.text((x_px, y_px), ch, fill=g_col, font=font)
                continue

            t = min(1.0, max(0.0, (val - 0.06) / 1.08))
            if theme_name == "obsidian":
                t = t ** 1.32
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
    glow_wide = glow_img.filter(ImageFilter.GaussianBlur(radius=14.5))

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

        yaw = 0.12 + t * 0.85
        pitch = 0.72 + 0.50 * ease_out_cubic(min(1.0, t * 1.25))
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
