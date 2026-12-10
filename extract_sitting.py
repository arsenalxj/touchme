import argparse
import os
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "parts"
SRC_PATH = ROOT / "sitting_candidates" / "flow_low_4.jpg"
HEAD_PATH = OUT_DIR / "head_full.png"

# Measured exact alignment to place standing head_full.png onto 756x1344 sitting body
# Standing head pivot: (u=0.50 -> 378.0, v=0.202 -> 271.488)
SITTING_HEAD_SCALE = 0.945
SITTING_PIVOT_X = 512.0
SITTING_PIVOT_Y = 321.0

# Measured exact anatomical knee joint pivot of foreground crossed leg on 756x1344
SITTING_KNEE_X = 340.0
SITTING_KNEE_Y = 618.0


def build_bg_mask(rgb, thresh=18.0):
    """Flood-fill exterior white background + verified interior chair/leg white gaps (preserving white blouse!)."""
    h, w, _ = rgb.shape
    dist = np.max(255.0 - rgb, axis=2)
    is_white = dist < thresh

    bg = np.zeros((h, w), dtype=bool)
    q = deque()

    # 1. Seed all 4 borders
    for x in range(w):
        if is_white[0, x] and not bg[0, x]:
            bg[0, x] = True
            q.append((0, x))
        if is_white[h - 1, x] and not bg[h - 1, x]:
            bg[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_white[y, 0] and not bg[y, 0]:
            bg[y, 0] = True
            q.append((y, 0))
        if is_white[y, w - 1] and not bg[y, w - 1]:
            bg[y, w - 1] = True
            q.append((y, w - 1))

    # 2. Seed verified enclosed white gaps strictly below the white blouse (y >= 575):
    #    - left armrest gap: x=[242..303], y=[585..697]
    #    - leg / chair pneumatic stem gap: x=[402..443], y=[906..987]
    #    - caster base gap: x=[533..552], y=[1004..1013]
    interior_seeds = [
        (640, 270),
        (945, 422),
        (1008, 542),
    ]
    for sy, sx in interior_seeds:
        if 0 <= sy < h and 0 <= sx < w and is_white[sy, sx] and not bg[sy, sx]:
            bg[sy, sx] = True
            q.append((sy, sx))

    while q:
        y, x = q.popleft()
        if y > 0 and not bg[y - 1, x] and is_white[y - 1, x]:
            bg[y - 1, x] = True
            q.append((y - 1, x))
        if y + 1 < h and not bg[y + 1, x] and is_white[y + 1, x]:
            bg[y + 1, x] = True
            q.append((y + 1, x))
        if x > 0 and not bg[y, x - 1] and is_white[y, x - 1]:
            bg[y, x - 1] = True
            q.append((y, x - 1))
        if x + 1 < w and not bg[y, x + 1] and is_white[y, x + 1]:
            bg[y, x + 1] = True
            q.append((y, x + 1))

    return bg, dist


def make_clean_rgba(rgb, bg, dist):
    """Anti-aliased alpha + 4px interior color bleeding (zero white halo on dark desktop themes)."""
    h, w, _ = rgb.shape
    fg = (~bg).astype(np.float32)
    bg_img = Image.fromarray((bg.astype(np.uint8) * 255))
    bg_dil1 = np.array(bg_img.filter(ImageFilter.MaxFilter(3))) > 0
    bg_dil2 = np.array(bg_img.filter(ImageFilter.MaxFilter(5))) > 0
    edge_band = (~bg) & bg_dil2

    alpha = fg.copy()
    soft_a = np.clip((dist - 16.0) / 72.0, 0.0, 1.0)
    is_light_edge = edge_band & (dist < 105.0)
    alpha[is_light_edge] = np.minimum(alpha[is_light_edge], soft_a[is_light_edge])
    outer1 = (~bg) & bg_dil1
    alpha[outer1] = np.minimum(alpha[outer1], np.clip((dist[outer1] - 14.0) / 52.0, 0.0, 0.92))

    # Alpha-bleed interior colors outward 4px so WebGL linear filtering has zero white fringe
    solid = alpha > 0.85
    out_rgb = rgb.copy()
    filled = solid.copy()
    for _ in range(4):
        need = (~filled) & (
            np.roll(filled, 1, axis=0) | np.roll(filled, -1, axis=0) |
            np.roll(filled, 1, axis=1) | np.roll(filled, -1, axis=1)
        )
        if not np.any(need):
            break
        acc = np.zeros_like(out_rgb)
        cnt = np.zeros((h, w, 1), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            sf = np.roll(np.roll(filled, dy, axis=0), dx, axis=1)
            sc = np.roll(np.roll(out_rgb, dy, axis=0), dx, axis=1)
            m = (need & sf)[..., None]
            acc += np.where(m, sc, 0.0)
            cnt += m.astype(np.float32)
        upd = need & (cnt[..., 0] > 0)
        out_rgb[upd] = acc[upd] / cnt[upd]
        filled[upd] = True

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return rgba


def headrest_top_y(x):
    """Exact smooth top contour of the black leather headrest matching measured flanks:
    Left bolster seam at x=415 -> y=240, rising smoothly to center headrest plateau y=225 across x=442..600."""
    # Smooth step rise from left bolster (x=414, y=240.5) to center cushion (x=446, y=225.5)
    t = np.clip((x - 414.0) / 34.0, 0.0, 1.0)
    s = t * t * (3.0 - 2.0 * t)
    y_left_rise = 240.5 * (1.0 - s) + 225.5 * s
    # Gentle natural slight dome across center cushion (x=446..595 -> y=224.2..225.5)
    dome = -1.2 * np.sin(np.clip((x - 446.0) / 149.0, 0.0, 1.0) * np.pi)
    return y_left_rise + dome


def reconstruct_headless_body(rgba, orig_rgb):
    """Remove original head/hair cleanly and reconstruct black leather headrest + skin neck stump."""
    out = rgba.copy().astype(np.float32)
    h, w, _ = out.shape
    yy, xx = np.indices((h, w))

    r, g, b = orig_rgb[..., 0], orig_rgb[..., 1], orig_rgb[..., 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    top_curve = headrest_top_y(xx)

    # 1. Clear ALL head/hair pixels strictly above headrest top_curve (zero stray pink/purple crown!)
    above_headrest = (xx >= 380) & (xx <= 620) & (yy >= 80) & (yy < top_curve - 1.5)
    out[above_headrest, 3] = 0.0

    # 2. Protect authentic untouched neck skin & collarbone (y >= 314, x in [487..546])
    #    and white shirt collar/blouse below collar_y!
    collar_y = np.where(
        xx < 488,
        325.0 + np.clip((488.0 - xx) / 76.0, 0.0, 1.0) * 32.0,
        np.where(
            xx > 544,
            322.0 + np.clip((xx - 544.0) / 62.0, 0.0, 1.0) * 28.0,
            322.0
        )
    )
    is_real_neck_skin = (yy >= 312) & (yy <= 345) & (xx >= 488) & (xx <= 544) & ((r - b) > 14.0) & (luma > 135.0)
    is_blouse = (yy >= collar_y - 3.0) & (luma > 180.0) & ((r - b) < 38.0)
    blouse_dil = np.array(
        Image.fromarray((is_blouse.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(5))
    ) > 0
    protect_body = is_real_neck_skin | is_blouse | (blouse_dil & (yy >= collar_y - 5.0))

    # 3. Identify head/hair/face pixels overlapping the leather headrest
    is_purple_hair = ((b - g) > 3.0) & (luma < 175.0)
    is_face_or_glasses = (yy <= 314) & (xx >= 425) & (xx <= 582) & (luma > 90.0)
    head_ellipse = (((xx - 504.0) / 96.0) ** 2 + ((yy - 256.0) / 92.0) ** 2) <= 1.0
    # Also catch lower dark hair tips hanging down to y=348 on left/right of neck (outside white collar)
    lower_hair_L = (xx >= 418) & (xx <= 490) & (yy >= 295) & (yy <= 350) & (is_purple_hair | (luma < 115.0))
    lower_hair_R = (xx >= 542) & (xx <= 596) & (yy >= 295) & (yy <= 350) & (is_purple_hair | (luma < 115.0))

    in_headrest_box = (xx >= 414) & (xx <= 596) & (yy >= top_curve - 1.2) & (yy <= collar_y + 10.0)
    replace_leather = in_headrest_box & (
        head_ellipse | is_purple_hair | is_face_or_glasses | lower_hair_L | lower_hair_R
    ) & (~protect_body)

    rep_dil = np.array(
        Image.fromarray((replace_leather.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(7))
    ) > 0
    replace_leather = rep_dil & in_headrest_box & (~protect_body)

    # Synthesize matching charcoal tufted leather cushion (matching real chair right bolster tone & specular)
    y_rel = np.clip((yy - top_curve).astype(np.float32), 0.0, 140.0)
    base_dark = np.array([58.0, 58.0, 62.0], dtype=np.float32)
    # Soft glossy leather top sheen band + gentle vertical pillow contour
    highlight_band = np.exp(-0.5 * ((y_rel - 18.0) / 10.0) ** 2)[..., None] * 24.0
    cushion_shade = (1.0 - 0.14 * (((xx - 508.0) / 92.0) ** 2))[..., None]
    # Subtle vertical bolster crease seam on left (x=428) matching right bolster seam (x=612)
    seam_L = np.exp(-0.5 * ((xx - 434.0) / 2.2) ** 2) * np.clip((y_rel - 8.0) / 16.0, 0.0, 1.0)
    leather_rgb = (base_dark + highlight_band) * cushion_shade * (1.0 - 0.38 * seam_L[..., None])

    # Crisp 2.4px manhwa dark ink outline along the top contour of the headrest
    top_outline = np.clip(1.0 - np.abs(y_rel - 1.2) / 1.7, 0.0, 1.0)[..., None]
    ink_rgb = np.array([22.0, 20.0, 24.0], dtype=np.float32)
    leather_rgb = leather_rgb * (1.0 - top_outline * 0.85) + ink_rgb * (top_outline * 0.85)

    mask_soft = np.array(
        Image.fromarray((replace_leather.astype(np.uint8) * 255)).filter(ImageFilter.GaussianBlur(radius=2.0)),
        dtype=np.float32
    ) / 255.0
    mask_soft[yy < top_curve - 1.0] = 0.0
    mask_soft[protect_body] = 0.0

    m3 = mask_soft[..., None]
    out[..., :3] = out[..., :3] * (1.0 - m3) + leather_rgb * m3
    top_aa = np.clip((yy - (top_curve - 1.0)) / 1.8, 0.0, 1.0)
    leather_alpha = np.where(replace_leather, top_aa * 255.0, out[..., 3])
    out[..., 3] = np.maximum(out[..., 3] * (1.0 - mask_soft), leather_alpha)

    # 4. Reconstruct clean anatomical neck stump from y=274..330 (smoothly aligned to real lower neck x=[486..540], zero bump!)
    skin_base = orig_rgb[324:332, 504:524].mean(axis=(0, 1))
    # Real visible neck at y=326 spans x=[486, 540] (cx=513, hw=27.0); gently tapers upward to cx=510.5, hw=24.5
    y_norm = np.clip((yy - 274.0) / (330.0 - 274.0), 0.0, 1.0)
    neck_cx = 510.5 + 2.5 * y_norm
    neck_hw = 24.5 + 2.5 * y_norm
    dx_neck = np.abs(xx - neck_cx)

    in_neck_y = (yy >= 274) & (yy <= 330)
    in_neck = in_neck_y & (dx_neck <= neck_hw + 1.5)

    # First erase any stray original skin/bump pixel sticking outside neck_hw in y=274..324
    neck_outer_clean = (yy >= 274) & (yy <= 324) & (dx_neck > neck_hw + 0.5) & (dx_neck <= neck_hw + 12.0) & (~is_blouse)
    out[neck_outer_clean, :3] = leather_rgb[neck_outer_clean]

    chin_shadow = 1.0 - 0.10 * np.exp(-0.5 * ((yy - 296.0) / 14.0) ** 2)
    side_shade = 1.0 - 0.08 * np.clip(dx_neck / neck_hw, 0.0, 1.0) ** 2
    neck_rgb = skin_base[None, None, :] * (chin_shadow * side_shade)[..., None]

    neck_edge = np.clip(1.0 - np.abs(dx_neck - (neck_hw - 0.5)) / 1.4, 0.0, 1.0)[..., None]
    neck_ink = np.array([72.0, 46.0, 44.0], dtype=np.float32)
    neck_rgb = neck_rgb * (1.0 - neck_edge * 0.85) + neck_ink * (neck_edge * 0.85)

    neck_alpha = np.where(in_neck, 1.0, 0.0)
    neck_alpha *= np.clip((neck_hw + 1.0 - dx_neck) / 1.4, 0.0, 1.0)
    neck_alpha *= np.where(yy > 320, np.clip((330.0 - yy) / 10.0, 0.0, 1.0), 1.0)
    neck_alpha *= np.where(yy < 278, np.clip((yy - 273.0) / 4.0, 0.0, 1.0), 1.0)

    na3 = neck_alpha[..., None]
    out[..., :3] = out[..., :3] * (1.0 - na3) + neck_rgb * na3
    out[..., 3] = np.maximum(out[..., 3], neck_alpha * 255.0)

    # 5. Clean ALL static leftover purple hair flicks overlapping the left/right white shirt collar!
    #    - Above collar_y: replace with dark leather headrest
    #    - Inside collar (yy >= collar_y, dark purple hair pixels on collar surface): replace with clean collar white
    collar_white = np.array([236.0, 229.0, 234.0], dtype=np.float32)
    left_flick = (xx >= 442) & (xx <= 486) & (yy >= 316) & (yy <= 360) & (is_purple_hair | (luma < 148.0)) & (~is_real_neck_skin)
    right_flick = (xx >= 540) & (xx <= 576) & (yy >= 316) & (yy <= 354) & (is_purple_hair | (luma < 148.0)) & (~is_real_neck_skin)
    # Protect the main crisp lower collar V-fold ink lines below y=346 on left & y=344 on right
    stray_above = (left_flick | right_flick) & (yy < collar_y + 1.5)
    stray_on_collar = (left_flick | right_flick) & (yy >= collar_y + 1.5) & (yy <= collar_y + 18.0) & is_purple_hair
    if np.any(stray_above):
        sa = np.array(
            Image.fromarray((stray_above.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(radius=0.8)),
            dtype=np.float32
        ) / 255.0
        sa[in_neck | is_real_neck_skin | (yy >= collar_y + 2.0)] = 0.0
        out[..., :3] = out[..., :3] * (1.0 - sa[..., None]) + leather_rgb * sa[..., None]
    if np.any(stray_on_collar):
        sc = np.array(
            Image.fromarray((stray_on_collar.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(radius=0.8)),
            dtype=np.float32
        ) / 255.0
        sc[in_neck | is_real_neck_skin | (yy < collar_y + 1.0)] = 0.0
        out[..., :3] = out[..., :3] * (1.0 - sc[..., None]) + collar_white * sc[..., None]

    return np.clip(out, 0, 255).astype(np.uint8)


def composite_head_on_sitting(body_img, head_img, rot_deg=0.0):
    """Render the QA head using the sitting pivot and the runtime collar fragment shader."""
    w, h = head_img.size
    pivot_x, pivot_y = 0.5 * w, 0.202 * h
    c, s = np.cos(np.deg2rad(rot_deg)), np.sin(np.deg2rad(rot_deg))

    # The transformed alpha bounds include one texel for GL_LINEAR filtering.
    left, top, right, bottom = head_img.getchannel("A").getbbox()
    dx = np.array([left - 1, right + 1, left - 1, right + 1]) - pivot_x
    dy = np.array([top - 1, top - 1, bottom + 1, bottom + 1]) - pivot_y
    xs = SITTING_PIVOT_X + SITTING_HEAD_SCALE * (c * dx + s * dy)
    ys = SITTING_PIVOT_Y + SITTING_HEAD_SCALE * (-s * dx + c * dy)
    x0, y0 = int(np.floor(xs.min())), int(np.floor(ys.min()))
    y, x = np.ogrid[y0:int(np.ceil(ys.max())), x0:int(np.ceil(xs.max()))]
    dx = (x + 0.5 - SITTING_PIVOT_X) / SITTING_HEAD_SCALE
    dy = (y + 0.5 - SITTING_PIVOT_Y) / SITTING_HEAD_SCALE
    src_x, src_y = pivot_x + c * dx - s * dy, pivot_y + s * dx + c * dy
    u, v = src_x / w, src_y / h

    # The shader classifies interpolated straight RGBA, before premultiplication.
    sx, sy = np.clip(src_x - 0.5, 0, w - 1), np.clip(src_y - 0.5, 0, h - 1)
    ix, iy = sx.astype(int), sy.astype(int)
    jx, jy = np.minimum(ix + 1, w - 1), np.minimum(iy + 1, h - 1)
    fx, fy = (sx - ix)[..., None], (sy - iy)[..., None]
    tex = np.asarray(head_img)
    rgba = ((1 - fy) * ((1 - fx) * tex[iy, ix] + fx * tex[iy, jx]) +
            fy * ((1 - fx) * tex[jy, ix] + fx * tex[jy, jx])) / 255.0

    def smoothstep(lo, hi, value):
        t = np.clip((value - lo) / (hi - lo), 0, 1)
        return t * t * (3 - 2 * t)

    chin = (v > 0.1972) & (np.abs(u - 0.5) < 0.032)
    rgba[..., 3][chin] *= 1 - smoothstep(0.1972, 0.1992, v[chin])
    collar = (v > 0.186) & (np.abs(u - 0.5) > 0.030) & (rgba[..., 2] - rgba[..., 1] < 0.045)
    red, green, blue = rgba[collar, :3].T
    luma = 0.299 * red + 0.587 * green + 0.114 * blue
    rgba[..., 3][collar] *= 1 - smoothstep(0.46, 0.62, luma)

    comp = body_img.copy()
    comp.alpha_composite(Image.fromarray(np.rint(rgba * 255).astype(np.uint8)), (x0, y0))
    return comp


def trace_leg_boundary(orig_rgb, guide_pts, search_half=7):
    """Refine a polyline along the darkest manhwa ink contour within +/-search_half px horizontally."""
    h, w, _ = orig_rgb.shape
    luma = 0.299 * orig_rgb[..., 0] + 0.587 * orig_rgb[..., 1] + 0.114 * orig_rgb[..., 2]
    ys_g = np.array([p[1] for p in guide_pts], dtype=np.float32)
    xs_g = np.array([p[0] for p in guide_pts], dtype=np.float32)

    y_min, y_max = int(ys_g[0]), int(ys_g[-1])
    xs_out = np.zeros(h, dtype=np.float32)
    xs_interp = np.interp(np.arange(y_min, y_max + 1), ys_g, xs_g)
    raw = np.zeros(y_max - y_min + 1, dtype=np.float32)
    for i, y in enumerate(range(y_min, y_max + 1)):
        cx = int(round(xs_interp[i]))
        x0 = max(0, cx - search_half)
        x1 = min(w - 1, cx + search_half)
        seg = luma[y, x0:x1 + 1]
        # Prefer darkest ink pixel with gentle quadratic bias toward guide center
        offsets = np.arange(x0, x1 + 1) - xs_interp[i]
        score = seg + 1.8 * (offsets ** 2)
        raw[i] = x0 + int(np.argmin(score))

    # Smooth 7-tap moving average so silhouette is silky without stairsteps
    kernel = np.array([1, 2, 3, 4, 3, 2, 1], dtype=np.float32)
    kernel /= kernel.sum()
    padded = np.pad(raw, 3, mode="edge")
    smooth = np.convolve(padded, kernel, mode="valid")
    xs_out[y_min:y_max + 1] = smooth
    xs_out[:y_min] = smooth[0]
    xs_out[y_max + 1:] = smooth[-1]
    return xs_out


def split_foreground_leg(body_rgba, orig_rgb):
    """Split the entire crossed lower leg (from real knee joint (340,618) down through full calf & red-sole stiletto)
    into a dedicated foreground RGBA layer, and cleanly inpaint the chair seat & rear knee behind it on body_rgba."""
    h, w, _ = body_rgba.shape
    yy, xx = np.indices((h, w))

    # Smooth hand-verified contour splines matching the exact OUTER edge of the foreground calf's crisp black ink outline
    left_guide = [
        (312, 580), (298, 600), (288, 620), (278, 640), (269, 660),
        (260, 680), (252, 700), (245, 720), (239, 740), (233, 760),
        (226, 780), (218, 800), (208, 820), (196, 840), (184, 860),
        (173, 880), (158, 900), (144, 920), (126, 945),
    ]
    right_guide = [
        (384, 620), (380, 645), (373, 665), (367, 680), (360, 700),
        (353, 720), (344, 740), (334, 760), (322, 780), (308, 800),
        (295, 820), (283, 840), (270, 860), (256, 880), (243, 900),
        (231, 920), (226, 945),
    ]
    k9 = np.array([1, 2, 3, 4, 5, 4, 3, 2, 1], dtype=np.float32); k9 /= k9.sum()
    x_left_raw = np.interp(np.arange(h), [p[1] for p in left_guide], [p[0] for p in left_guide]).astype(np.float32)
    x_right_raw = np.interp(np.arange(h), [p[1] for p in right_guide], [p[0] for p in right_guide]).astype(np.float32)
    x_left = np.convolve(np.pad(x_left_raw, 4, mode="edge"), k9, mode="valid")
    x_right = np.convolve(np.pad(x_right_raw, 4, mode="edge"), k9, mode="valid")

    xL_2d = x_left[yy]
    xR_2d = x_right[yy]

    hinge_y = 604.0 + (xx - 296.0) * (642.0 - 604.0) / (380.0 - 296.0)
    top_cap_fade = np.clip((yy - (hinge_y - 28.0)) / 36.0, 0.0, 1.0)

    # Connected-component extraction STRICTLY below chair seat bottom (y >= 840) -> zero dark seat notch!
    src_solid = body_rgba[..., 3] > 8
    shoe_region_cand = src_solid & (yy >= 840) & (yy <= 1145) & (xx <= 286)
    shoe_cc = np.zeros((h, w), dtype=bool)
    q = deque([(930, 180)])
    shoe_cc[930, 180] = True
    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not shoe_cc[ny, nx] and shoe_region_cand[ny, nx]:
                shoe_cc[ny, nx] = True
                q.append((ny, nx))

    # Crisp 1.4px AA strictly keeping the foreground calf's OWN silhouette on left & right!
    aa_L = np.clip((xx - (xL_2d - 0.5)) / 1.6, 0.0, 1.0)
    aa_R = np.clip(((xR_2d + 1.2) - xx) / 1.6, 0.0, 1.0)
    calf_a = aa_L * aa_R * top_cap_fade * ((yy >= 572) & (yy <= 846)).astype(np.float32)

    fg_alpha = np.maximum(calf_a, shoe_cc.astype(np.float32))
    src_a = body_rgba[..., 3].astype(np.float32) / 255.0
    leg_fg_f = body_rgba.copy().astype(np.float32)
    leg_fg_f[..., 3] = np.clip(fg_alpha * src_a * 255.0, 0, 255)

    # Restore a continuous 2.6px crisp manhwa dark ink contour along the foreground calf's RIGHT edge (y=645..848)
    # so it merges seamlessly with ZERO break into the untouched original black outline at y >= 840!
    ink_calf = np.array([22.0, 16.0, 20.0], dtype=np.float32)
    # Center the 2.6px stroke cleanly inside the right edge [xR_2d - 2.0 .. xR_2d + 0.8]
    dist_r_ink = np.abs(xx - (xR_2d - 0.8))
    r_ink_w = np.clip(1.0 - dist_r_ink / 1.55, 0.0, 1.0)
    # Smooth vertical fade-in at knee crease (y=642..658) and seamless handoff into original ink at y=838..850
    v_ink_env = np.clip((yy - 642.0) / 16.0, 0.0, 1.0) * np.clip((850.0 - yy) / 10.0, 0.0, 1.0)
    stroke_w = (r_ink_w * v_ink_env * 0.90)[..., None]
    leg_fg_f[..., :3] = leg_fg_f[..., :3] * (1.0 - stroke_w) + ink_calf * stroke_w
    leg_fg = np.clip(leg_fg_f, 0, 255).astype(np.uint8)

    # 2. Cleanly erase ENTIRE dangling calf + its original right ink line + cast crease (up to xR_2d + 10px!)
    #    from body_bg and feather reconstructed rear knee invisibly into untouched rear knee!
    body_bg = body_rgba.copy().astype(np.float32)

    rear_leg_L_pts = [(368, 650), (355, 675), (341, 705), (329, 740), (319, 780), (312, 815), (308, 845), (306, 945)]
    x_rear_L = np.interp(np.arange(h), [p[1] for p in rear_leg_L_pts], [p[0] for p in rear_leg_L_pts])
    x_rear_L_2d = x_rear_L[yy]

    shoe_cc_dil = np.array(
        Image.fromarray((shoe_cc.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(5))
    ) > 0
    in_remove_calf = (yy >= 648) & (yy <= 846) & (xx >= xL_2d - 2.5) & (xx <= xR_2d + 10.0)
    clear_mask = (in_remove_calf & (yy >= hinge_y + 18.0)) | (shoe_cc_dil & (yy >= 838))
    body_bg[clear_mask, 3] = 0.0

    # Measured exact chair seat bottom curve matching real visible flanks:
    # Left bolster bottom (215, 810) -> seamless through (255, 825) -> exact real right seat edge (292, 835), (305, 837), (315, 839)
    y_seat_top = np.interp(xx, [195, 225, 260, 345], [728, 706, 695, 695])
    y_seat_bot = np.interp(xx, [195, 215, 255, 292, 308, 345], [798, 810, 825, 835, 838, 842])

    # Reconstruct (a) Black leather seat cushion behind calf (0px continuous curve meeting real seat bottom!)
    in_seat_fill = clear_mask & (xx >= 205) & (xx <= x_rear_L_2d + 3.0) & (yy >= y_seat_top) & (yy <= y_seat_bot + 1.2)
    seat_v = np.clip((yy - y_seat_top) / np.maximum(1.0, y_seat_bot - y_seat_top), 0.0, 1.0)
    seat_base = np.array([50.0, 51.0, 55.0], dtype=np.float32)
    seat_sheen = np.exp(-0.5 * ((seat_v - 0.24) / 0.14) ** 2)[..., None] * 28.0
    seat_bot_shade = (1.0 - 0.34 * (seat_v ** 2))[..., None]
    seat_rgb = (seat_base + seat_sheen) * seat_bot_shade
    edge_top = np.clip(1.0 - np.abs(yy - y_seat_top) / 2.0, 0.0, 1.0)[..., None]
    edge_bot = np.clip(1.0 - np.abs(yy - (y_seat_bot - 0.8)) / 2.4, 0.0, 1.0)[..., None]
    ink_dark = np.array([22.0, 20.0, 24.0], dtype=np.float32)
    seat_edge = np.maximum(edge_top, edge_bot)
    seat_rgb = seat_rgb * (1.0 - seat_edge * 0.88) + ink_dark * (seat_edge * 0.88)

    body_bg[in_seat_fill, :3] = seat_rgb[in_seat_fill]
    aa_seat_bot = np.clip(((y_seat_bot + 1.0) - yy) / 1.5, 0.0, 1.0) * 255.0
    body_bg[in_seat_fill, 3] = aa_seat_bot[in_seat_fill]

    # Reconstruct (b) Rear supporting sheer-black-stocking leg behind calf with seamless 6px right-edge feather!
    # For y in [652..850], sample the EXACT clean rear-leg color right past the erased zone (xR + 10..15)
    # and smoothly bridge from rear leg left outline xl to xR + 10 with ZERO hard seam!
    for y in range(652, 850):
        xr_end = int(round(x_right[y] + 10.0))
        xl = x_rear_L[y]
        if xr_end <= xl:
            continue
        rx0 = min(w - 2, xr_end + 1)
        rx1 = min(w - 1, rx0 + 6)
        sample_col = orig_rgb[y, rx0:rx1].mean(axis=0)
        xs_fill = np.where((xx[y] >= xl - 1.5) & (xx[y] <= xr_end + 4) & (yy[y] >= hinge_y[y] + 18.0))[0]
        if len(xs_fill) == 0:
            continue
        span = max(10.0, float(xr_end) - xl)
        t_grad = np.clip((xs_fill - xl) / span, 0.0, 1.0)
        # Smooth natural shading that matches sample_col 100% at t_grad=1.0 -> ZERO seam!
        cyl_shade = 0.76 + 0.24 * t_grad
        cols = sample_col[None, :] * cyl_shade[:, None]
        ink_w = np.clip(1.0 - np.abs(xs_fill - (xl + 0.5)) / 1.5, 0.0, 1.0)[:, None]
        cols = cols * (1.0 - ink_w * 0.78) + ink_dark[None, :] * (ink_w * 0.78)
        # Feather smoothly into untouched rear knee over [xr_end - 2 .. xr_end + 4]
        blend_r = np.clip((xr_end + 4.0 - xs_fill) / 6.0, 0.0, 1.0)
        aa_l = np.clip((xs_fill - (xl - 1.0)) / 1.5, 0.0, 1.0)
        # Where body_bg was cleared (alpha=0), write full reconstructed pixel; in right feather zone blend smoothly!
        is_cleared = body_bg[y, xs_fill, 3] < 128.0
        w_blend = np.where(is_cleared, 1.0, blend_r) * aa_l
        body_bg[y, xs_fill, :3] = body_bg[y, xs_fill, :3] * (1.0 - w_blend[:, None]) + cols * w_blend[:, None]
        body_bg[y, xs_fill, 3] = np.maximum(body_bg[y, xs_fill, 3], aa_l * 255.0)

    return np.clip(body_bg, 0, 255).astype(np.uint8), leg_fg


def main():
    parser = argparse.ArgumentParser(description="Extract the sitting body, foreground leg and QA previews.")
    parser.add_argument("--source", type=Path, default=SRC_PATH, help="sitting source image (default: %(default)s)")
    parser.add_argument("--head", type=Path, default=HEAD_PATH, help="standing head layer (default: %(default)s)")
    args = parser.parse_args()
    head_img = Image.open(args.head).convert("RGBA")
    sit_rgb = np.array(
        Image.open(args.source).convert("RGB").resize((756, 1344), Image.Resampling.LANCZOS),
        dtype=np.float32
    )
    bg, dist = build_bg_mask(sit_rgb, thresh=18.0)
    full_rgba = make_clean_rgba(sit_rgb, bg, dist)
    body_full_rgba = reconstruct_headless_body(full_rgba, sit_rgb)

    # Split foreground crossed lower leg (knee-to-red-sole-stiletto) cleanly from background sitting body!
    body_rgba, leg_fg_rgba = split_foreground_leg(body_full_rgba, sit_rgb)

    OUT_DIR.mkdir(exist_ok=True)
    out_body = os.path.join(OUT_DIR, "body_sitting.png")
    out_leg = os.path.join(OUT_DIR, "leg_sitting_fg.png")
    body_img = Image.fromarray(body_rgba)
    leg_img = Image.fromarray(leg_fg_rgba)
    body_img.save(out_body)
    leg_img.save(out_leg)

    ys, xs = np.where(body_rgba[..., 3] > 20)
    print(f"Saved {out_body}: bbox x=[{xs.min()},{xs.max()}], y=[{ys.min()},{ys.max()}], "
          f"u=[{xs.min()/756:.3f},{xs.max()/756:.3f}], v=[{ys.min()/1344:.3f},{ys.max()/1344:.3f}]")
    ly, lx = np.where(leg_fg_rgba[..., 3] > 20)
    print(f"Saved {out_leg}: bbox x=[{lx.min()},{lx.max()}], y=[{ly.min()},{ly.max()}], "
          f"u=[{lx.min()/756:.3f},{lx.max()/756:.3f}], v=[{ly.min()/1344:.3f},{ly.max()/1344:.3f}]")

    comp_base = Image.alpha_composite(body_img, leg_img)
    comp_0 = composite_head_on_sitting(comp_base, head_img, 0.0)
    comp_p12 = composite_head_on_sitting(comp_base, head_img, 12.0)
    comp_m12 = composite_head_on_sitting(comp_base, head_img, -12.0)

    # 1. Head closeup QA sheet
    crop_box = (330, 100, 700, 440)
    cw, ch = crop_box[2] - crop_box[0], crop_box[3] - crop_box[1]
    sheet = Image.new("RGB", (cw * 4, ch), (235, 228, 232))
    arr_s = np.array(sheet)
    yy, xx = np.indices((ch, cw * 4))
    cb = ((xx // 14) + (yy // 14)) % 2 == 0
    arr_s[cb] = [242, 237, 240]
    arr_s[~cb] = [218, 210, 216]
    sheet = Image.fromarray(arr_s)
    for idx, im in enumerate([body_img, comp_0, comp_p12, comp_m12]):
        sub = im.crop(crop_box)
        sheet.paste(sub, (idx * cw, 0), sub)
    qa_head = os.path.join(OUT_DIR, "qa_sitting_head.jpg")
    sheet.save(qa_head, quality=94)
    print(f"Saved {qa_head}")

    # 2. Leg-split knee rotation QA sheet (5 panels: body_bg alone, leg_fg alone, 0 deg, +8 deg upward kick, -5 deg back swing)
    leg_crop = (20, 540, 560, 1280)
    lcw, lch = leg_crop[2] - leg_crop[0], leg_crop[3] - leg_crop[1]
    sw, sh = lcw // 2, lch // 2
    leg_sheet = Image.new("RGB", (sw * 5, sh), (235, 228, 232))
    arr_l = np.array(leg_sheet)
    yy3, xx3 = np.indices((sh, sw * 5))
    cb3 = ((xx3 // 14) + (yy3 // 14)) % 2 == 0
    arr_l[cb3] = [242, 237, 240]
    arr_l[~cb3] = [218, 210, 216]
    leg_sheet = Image.fromarray(arr_l)

    # PIL rotate(+deg) is CCW; CW upward kick for left-side leg is negative degrees in PIL!
    leg_up = leg_img.rotate(-8.0, resample=Image.Resampling.BICUBIC, center=(SITTING_KNEE_X, SITTING_KNEE_Y))
    leg_dn = leg_img.rotate(5.0, resample=Image.Resampling.BICUBIC, center=(SITTING_KNEE_X, SITTING_KNEE_Y))
    comp_up = Image.alpha_composite(body_img, leg_up)
    comp_dn = Image.alpha_composite(body_img, leg_dn)

    for idx, im in enumerate([body_img, leg_img, comp_base, comp_up, comp_dn]):
        sub = im.crop(leg_crop).resize((sw, sh), Image.Resampling.LANCZOS)
        leg_sheet.paste(sub, (idx * sw, 0), sub)
    qa_leg = os.path.join(OUT_DIR, "qa_sitting_leg_split.jpg")
    leg_sheet.save(qa_leg, quality=94)
    print(f"Saved {qa_leg}")

    # 3. Full-body dark & checkerboard QA sheet
    fw, fh = 378, 672
    full_qa = Image.new("RGB", (fw * 3, fh), (43, 18, 22))
    arr_f = np.array(full_qa)
    yy2, xx2 = np.indices((fh, fw * 2))
    cb2 = ((xx2 // 16) + (yy2 // 16)) % 2 == 0
    arr_f[:, :fw * 2][cb2] = [242, 237, 240]
    arr_f[:, :fw * 2][~cb2] = [218, 210, 216]
    full_qa = Image.fromarray(arr_f)
    for idx, im in enumerate([body_img, comp_0, comp_0]):
        th = im.resize((fw, fh), Image.Resampling.LANCZOS)
        full_qa.paste(th, (idx * fw, 0), th)
    qa_full = os.path.join(OUT_DIR, "qa_sitting_full.jpg")
    full_qa.save(qa_full, quality=93)
    print(f"Saved {qa_full}")


if __name__ == "__main__":
    main()
