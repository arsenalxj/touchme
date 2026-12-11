#!/usr/bin/env python3
"""
TouchMe Head v2 — High-Precision Single-Hop 1K Facial & Glasses Extractor + 5x Diff QA.

Combines battle-tested techniques from open-source NB3 Live2D pipelines:
  1. Multi-scale + rotation masked FFT + truncated-loss coordinate descent alignment (Live2D-like)
  2. Blank-socket RGB diff surgical eye splitting into sclera / iris / lash + 8-CC cleanup (NB3 WebGL2 Rig)
  3. Polar-coordinate iris highlight extraction & inpainting for Eye Jelly physics (Live2D Forge)
  4. Independent half-rim glasses extraction for 3D depth parallax & lens specular glint
  5. 3-panel Original | Rest Composite | 5x Diff Heatmap automated QA verification (Live2D Forge)

Usage:
  1) Generate `head_v2_work/flow_head_input_1024.png` (already prepared via --prep)
  2) In Google Flow (Nano Banana 3, 1:1), upload `flow_head_input_1024.png` and save outputs as:
       head_v2_work/flow_01_no_eyes.png   (or .jpg/.webp)
       head_v2_work/flow_02_no_glasses.png (or .jpg/.webp)
  3) Run:
       python3 extract_head_v2.py
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
WORK_DIR = ROOT / "head_v2_work"
PARTS_DIR = ROOT / "parts"
OUT_DIR = PARTS_DIR / "head_v2"

# Exact 256x256 ROI on 756x1344 master -> 4x integer upscale to 1024x1024
FULL_W, FULL_H = 756, 1344
ROI_X0, ROI_Y0, ROI_X1, ROI_Y1 = 242, 68, 498, 324
ROI_SCALE = 4
ROI_SIZE = 1024  # (ROI_X1 - ROI_X0) * ROI_SCALE

# Measured anatomical boxes in 756x1344 coordinates (converted to 1024 ROI space automatically)
# Verified on head_v2_work/diag_eyes_6x.png
EYE_L_FULL = (342, 179, 369, 200)   # viewer-left eye (cleanly right of purple side-hair strand, generous headroom for crease)
EYE_R_FULL = (389, 179, 423, 200)   # viewer-right eye
GLASSES_FULL = (334, 187, 429, 212) # half-rim glasses span (temple arms, bridge, bottom rims)


def full_box_to_roi(box):
    x0, y0, x1, y1 = box
    return (
        int((x0 - ROI_X0) * ROI_SCALE),
        int((y0 - ROI_Y0) * ROI_SCALE),
        int((x1 - ROI_X0) * ROI_SCALE),
        int((y1 - ROI_Y0) * ROI_SCALE),
    )


def find_input_image(stem: str) -> Path:
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        p = WORK_DIR / f"{stem}{ext}"
        if p.exists():
            return p
    raise FileNotFoundError(
        f"Missing {WORK_DIR / stem}.[png|jpg|webp]. Please save the Google Flow output there."
    )


def prepare_flow_input():
    """Crop 256x256 head ROI from kim_mijung_live2d_final.jpg and upscale exact 4x to 1024x1024."""
    WORK_DIR.mkdir(exist_ok=True)
    master = Image.open(ROOT / "kim_mijung_live2d_final.jpg").convert("RGB")
    roi = master.crop((ROI_X0, ROI_Y0, ROI_X1, ROI_Y1))
    roi_1024 = roi.resize((ROI_SIZE, ROI_SIZE), Image.Resampling.LANCZOS)
    out = WORK_DIR / "flow_head_input_1024.png"
    roi_1024.save(out)
    print(f"[prep] Saved {out} ({roi_1024.size})")
    return out


# ---------------------------------------------------------------------------
# 1. Subpixel Scale + Rotation + Translation Alignment (adapted from Live2D-like)
# ---------------------------------------------------------------------------
def warp_image_affine(img_rgb: np.ndarray, s: float, rdeg: float, dx: float, dy: float) -> np.ndarray:
    """Warp src image into ref frame: dst(x,y) samples src centered at (W/2,H/2)."""
    h, w = img_rgb.shape[:2]
    cx, cy = w * 0.5, h * 0.5
    rad = math.radians(rdeg)
    cs, sn = math.cos(rad), math.sin(rad)
    # Inverse mapping: src = R^-1 * (dst - center - (dx, dy)) / s + center
    A = cs / s
    B = sn / s
    C = -sn / s
    D = cs / s
    tx = cx + dx
    ty = cy + dy
    coef = (A, B, cx - (A * tx + B * ty), C, D, cy - (C * tx + D * ty))
    pil = Image.fromarray(np.clip(img_rgb, 0, 255).astype(np.uint8))
    warped = pil.transform((w, h), Image.Transform.AFFINE, coef, Image.Resampling.BICUBIC)
    return np.asarray(warped, dtype=np.float32)


def align_flow_to_ref(
    ref_rgb: np.ndarray,
    src_img: Image.Image,
    ignore_boxes_roi: list[tuple[int, int, int, int]],
) -> tuple[np.ndarray, dict]:
    """
    Align a Google Flow output (any resolution, slight scale/rotation/shift drift)
    back onto ref_rgb (1024x1024) using:
      1) Coarse gradient-FFT shift on downsampled image
      2) Truncated-loss coordinate descent on (scale, rot_deg, dx, dy) excluding edited zones.
    """
    src_resized = src_img.convert("RGB").resize((ROI_SIZE, ROI_SIZE), Image.Resampling.LANCZOS)
    src = np.asarray(src_resized, dtype=np.float32)

    # Build anchor mask: non-white character pixels OUTSIDE edited eye/glasses zones
    non_white = np.max(255.0 - ref_rgb, axis=2) > 18.0
    anchor = non_white.copy()
    for (x0, y0, x1, y1) in ignore_boxes_roi:
        anchor[max(0, y0):min(ROI_SIZE, y1), max(0, x0):min(ROI_SIZE, x1)] = False

    # Coarse 1/4-res gradient phase correlation for initial (dx, dy)
    down = 4
    r_sm = ref_rgb[::down, ::down].mean(axis=2)
    s_sm = src[::down, ::down].mean(axis=2)
    gr = np.hypot(np.diff(r_sm, axis=1, prepend=r_sm[:, :1]), np.diff(r_sm, axis=0, prepend=r_sm[:1, :]))
    gs = np.hypot(np.diff(s_sm, axis=1, prepend=s_sm[:, :1]), np.diff(s_sm, axis=0, prepend=s_sm[:1, :]))
    fr = np.fft.rfft2(gr)
    fs = np.fft.rfft2(gs)
    cross = fr * np.conj(fs)
    cross /= np.maximum(np.abs(cross), 1e-8)
    corr = np.fft.irfft2(cross, s=gr.shape)
    hh, ww = corr.shape
    iy, ix = np.unravel_index(np.argmax(corr), corr.shape)
    dy0 = float(iy if iy <= hh // 2 else iy - hh) * down
    dx0 = float(ix if ix <= ww // 2 else ix - ww) * down

    # Sample up to 8000 anchor points (prefer high-gradient lineart + interior)
    grad_full = np.hypot(
        np.diff(ref_rgb.mean(axis=2), axis=1, prepend=ref_rgb[:, :1].mean(axis=2)),
        np.diff(ref_rgb.mean(axis=2), axis=0, prepend=ref_rgb[:1, :].mean(axis=2)),
    )
    edge_anchor = anchor & (grad_full > 10.0)
    ys_e, xs_e = np.where(edge_anchor)
    ys_a, xs_a = np.where(anchor)
    rng = np.random.default_rng(42)
    n_e = min(5000, len(xs_e))
    n_a = min(3000, len(xs_a))
    ie = rng.choice(len(xs_e), n_e, replace=False) if n_e > 0 else np.array([], dtype=int)
    ia = rng.choice(len(xs_a), n_a, replace=False) if n_a > 0 else np.array([], dtype=int)
    px = np.concatenate([xs_e[ie], xs_a[ia]]).astype(np.float32)
    py = np.concatenate([ys_e[ie], ys_a[ia]]).astype(np.float32)
    ref_cols = ref_rgb[py.astype(int), px.astype(int)] / 255.0

    src_norm = src / 255.0
    cx, cy = ROI_SIZE * 0.5, ROI_SIZE * 0.5
    H, W = ROI_SIZE, ROI_SIZE

    def eval_loss(s, rdeg, dx, dy):
        rad = math.radians(rdeg)
        cs, sn = math.cos(rad), math.sin(rad)
        A, B = cs / s, sn / s
        C, D = -sn / s, cs / s
        tx, ty = cx + dx, cy + dy
        u = A * (px - tx) + B * (py - ty) + cx
        v = C * (px - tx) + D * (py - ty) + cy
        ok = (u >= 0) & (v >= 0) & (u < W - 1) & (v < H - 1)
        uc = np.clip(u, 0, W - 2)
        vc = np.clip(v, 0, H - 2)
        u0 = uc.astype(int)
        v0 = vc.astype(int)
        fu = (uc - u0)[:, None]
        fv = (vc - v0)[:, None]
        val = (
            src_norm[v0, u0] * (1 - fu) * (1 - fv)
            + src_norm[v0, u0 + 1] * fu * (1 - fv)
            + src_norm[v0 + 1, u0] * (1 - fu) * fv
            + src_norm[v0 + 1, u0 + 1] * fu * fv
        )
        # Truncated L1 loss (cap at 0.35 so local style variations don't pull alignment)
        d = np.minimum(np.abs(val - ref_cols).sum(axis=1), 0.35)
        d[~ok] = 0.35
        return float(d.mean())

    params = [1.0, 0.0, dx0, dy0]
    steps = [0.012, 0.6, 4.0, 4.0]
    best_loss = eval_loss(*params)
    for _ in range(8):
        improved = True
        while improved:
            improved = False
            for k in range(4):
                for sg in (1.0, -1.0):
                    cand = list(params)
                    cand[k] += sg * steps[k]
                    l = eval_loss(*cand)
                    if l < best_loss - 1e-6:
                        best_loss, params, improved = l, cand, True
        steps = [st * 0.5 for st in steps]

    aligned = warp_image_affine(src, *params)
    meta = {
        "scale": round(params[0], 5),
        "rot_deg": round(params[1], 3),
        "dx_px": round(params[2], 2),
        "dy_px": round(params[3], 2),
        "anchor_l1_loss": round(best_loss, 5),
    }
    return aligned, meta


def color_match_local(src_rgb: np.ndarray, ref_rgb: np.ndarray, ring_mask: np.ndarray) -> np.ndarray:
    """Match subtle global exposure/tint drift of Flow output onto ref_rgb using surrounding skin ring."""
    if ring_mask.sum() < 40:
        return src_rgb
    out = src_rgb.copy()
    for ch in range(3):
        s_vals = src_rgb[..., ch][ring_mask]
        r_vals = ref_rgb[..., ch][ring_mask]
        s_med = float(np.median(s_vals))
        r_med = float(np.median(r_vals))
        delta = np.clip(r_med - s_med, -18.0, 18.0)
        out[..., ch] = np.clip(out[..., ch] + delta, 0.0, 255.0)
    return out


# ---------------------------------------------------------------------------
# 2. Utilities: RGB edge bleed, 8-connected cleanup, tight crop saver
# ---------------------------------------------------------------------------
def bleed_rgb_into_transparent(arr: np.ndarray, iters: int = 4) -> np.ndarray:
    """Dilate valid RGB into transparent border pixels to prevent dark/colored WebGL mipmap fringes."""
    out = arr.copy()
    rgb = out[..., :3].astype(np.float32)
    a = out[..., 3] > 20
    for _ in range(iters):
        up = np.pad(a[:-1, :], ((1, 0), (0, 0)), constant_values=False)
        dn = np.pad(a[1:, :], ((0, 1), (0, 0)), constant_values=False)
        lt = np.pad(a[:, :-1], ((0, 0), (1, 0)), constant_values=False)
        rt = np.pad(a[:, 1:], ((0, 0), (0, 1)), constant_values=False)
        cnt = up.astype(np.float32) + dn + lt + rt
        fill = (~a) & (cnt > 0)
        if not np.any(fill):
            break
        acc = (
            np.pad(rgb[:-1, :], ((1, 0), (0, 0), (0, 0))) * up[..., None]
            + np.pad(rgb[1:, :], ((0, 1), (0, 0), (0, 0))) * dn[..., None]
            + np.pad(rgb[:, :-1], ((0, 0), (1, 0), (0, 0))) * lt[..., None]
            + np.pad(rgb[:, 1:], ((0, 0), (0, 1), (0, 0))) * rt[..., None]
        )
        rgb[fill] = acc[fill] / cnt[fill, None]
        a = a | fill
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    return out


def keep_main_strokes(arr: np.ndarray, min_area: int = 24, max_dist_from_main: float = 180.0) -> np.ndarray:
    """Remove isolated specks via 8-connected components (adapted from NB3 WebGL2 Rig)."""
    out = arr.copy()
    mask = out[..., 3] > 20
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return out
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    sub = mask[y0:y1, x0:x1]
    sh, sw = sub.shape
    visited = np.zeros((sh, sw), dtype=bool)
    comps = []
    for r in range(sh):
        for c in range(sw):
            if sub[r, c] and not visited[r, c]:
                stack = [(r, c)]
                visited[r, c] = True
                pts = []
                while stack:
                    cr, cc = stack.pop()
                    pts.append((cr, cc))
                    for dr in (-1, 0, 1):
                        for dc in (-1, 0, 1):
                            nr, nc = cr + dr, cc + dc
                            if 0 <= nr < sh and 0 <= nc < sw and sub[nr, nc] and not visited[nr, nc]:
                                visited[nr, nc] = True
                                stack.append((nr, nc))
                comps.append(pts)
    if not comps:
        return out
    comps.sort(key=len, reverse=True)
    main_pts = np.array(comps[0])
    m_cy, m_cx = float(main_pts[:, 0].mean()), float(main_pts[:, 1].mean())
    keep = np.zeros((sh, sw), dtype=bool)
    for idx, pts in enumerate(comps):
        if idx == 0:
            for r, c in pts:
                keep[r, c] = True
            continue
        if len(pts) < min_area:
            continue
        arr_p = np.array(pts)
        cy, cx = float(arr_p[:, 0].mean()), float(arr_p[:, 1].mean())
        if math.hypot(cx - m_cx, cy - m_cy) <= max_dist_from_main:
            for r, c in pts:
                keep[r, c] = True
    keep_dil = np.array(Image.fromarray((keep * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 128
    sub_out = out[y0:y1, x0:x1]
    sub_out[~keep_dil] = 0
    out[y0:y1, x0:x1] = sub_out
    return out


def save_tight_part_roi(arr_1024: np.ndarray, filename: str, pad: int = 8, downscale: int = 2):
    """
    Save tight-cropped part from 1024 ROI space (downscaled by `downscale`, default 2x -> 2x native HD!)
    and return normalized UV bounds in full 756x1344 character space.
    """
    ys, xs = np.where(arr_1024[..., 3] > 8)
    if len(xs) == 0:
        raise RuntimeError(f"Empty alpha for {filename}")
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(ROI_SIZE, int(xs.max()) + 1 + pad)
    y1 = min(ROI_SIZE, int(ys.max()) + 1 + pad)
    crop = bleed_rgb_into_transparent(arr_1024[y0:y1, x0:x1])
    im = Image.fromarray(crop, "RGBA")
    if downscale > 1:
        nw = max(4, int(round(im.width / downscale)))
        nh = max(4, int(round(im.height / downscale)))
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    im.save(OUT_DIR / filename)

    # Convert ROI pixel box to full 756x1344 UV coords
    u0 = (ROI_X0 + x0 / ROI_SCALE) / FULL_W
    v0 = (ROI_Y0 + y0 / ROI_SCALE) / FULL_H
    u1 = (ROI_X0 + x1 / ROI_SCALE) / FULL_W
    v1 = (ROI_Y0 + y1 / ROI_SCALE) / FULL_H
    return {
        "file": filename,
        "uv_bounds": [round(u0, 6), round(v0, 6), round(u1, 6), round(v1, 6)],
        "roi_box": [x0, y0, x1, y1],
        "png_size": [im.width, im.height],
    }


# ---------------------------------------------------------------------------
# 3. Polar-Coordinate Iris Gloss Extraction & Inpainting (adapted from Live2D Forge)
# ---------------------------------------------------------------------------
def extract_iris_gloss_polar(iris_rgba: np.ndarray, icx: float, icy: float, rx: float, ry: float):
    """
    Split bright specular catchlights inside the iris into an independent `gloss` layer
    and polar-coordinate inpaint the iris behind them so Eye Jelly bounce reveals clean iris color.
    """
    h, w = iris_rgba.shape[:2]
    rgb = iris_rgba[..., :3].astype(np.float32)
    a = iris_rgba[..., 3].astype(np.float32) / 255.0
    lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    cmax = np.max(rgb, axis=2)
    cmin = np.min(rgb, axis=2)
    sat = (cmax - cmin) / np.maximum(cmax, 1.0)

    yy, xx = np.mgrid[0:h, 0:w]
    rnorm = np.hypot((xx - icx) / max(1.0, rx), (yy - icy) / max(1.0, ry))
    inner = (a > 0.35) & (rnorm < 0.88)

    # Adaptive bright low-chroma highlight detection inside Kim Mijung's cool lavender-grey iris
    inner_lums = lum[inner]
    if len(inner_lums) < 20:
        return iris_rgba.copy(), np.zeros_like(iris_rgba)
    p90 = float(np.percentile(inner_lums, 90))
    gloss_thresh = max(178.0, min(228.0, p90 + 18.0))
    gloss_mask = inner & (lum > gloss_thresh) & (sat < 0.24)

    # Keep modest area only (0.2%..10% of iris)
    frac = gloss_mask.sum() / max(1, inner.sum())
    if gloss_mask.sum() < 6 or frac > 0.14:
        return iris_rgba.copy(), np.zeros_like(iris_rgba)

    # Soft gloss alpha & hole mask for polar inpainting
    gloss_soft = np.clip((lum - (gloss_thresh - 14.0)) / 32.0, 0.0, 1.0) * inner.astype(np.float32)
    gloss_soft = np.where(gloss_soft < 0.08, 0.0, gloss_soft)
    hole = np.array(Image.fromarray((gloss_mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 128

    # Polar binning (18 radial x 24 angular bins) to inpaint iris cleanly behind catchlight
    n_rad, n_ang = 18, 24
    rad_sum = np.zeros((n_rad, 3), dtype=np.float32)
    rad_cnt = np.zeros(n_rad, dtype=np.float32)
    cell_sum = np.zeros((n_rad, n_ang, 3), dtype=np.float32)
    cell_cnt = np.zeros((n_rad, n_ang), dtype=np.float32)

    valid_src = inner & (~hole)
    vy, vx = np.where(valid_src)
    if len(vx) < 12:
        return iris_rgba.copy(), np.zeros_like(iris_rgba)

    vdx = (vx - icx) / max(1.0, rx)
    vdy = (vy - icy) / max(1.0, ry)
    vr = np.clip(np.hypot(vdx, vdy), 0.0, 0.999)
    vang = (np.arctan2(vdy, vdx) + math.pi) / (2.0 * math.pi)
    vrb = np.clip((vr * n_rad).astype(int), 0, n_rad - 1)
    vab = np.clip((vang * n_ang).astype(int), 0, n_ang - 1)
    for k in range(len(vx)):
        col = rgb[vy[k], vx[k]]
        rad_sum[vrb[k]] += col
        rad_cnt[vrb[k]] += 1.0
        cell_sum[vrb[k], vab[k]] += col
        cell_cnt[vrb[k], vab[k]] += 1.0

    def_col = rgb[valid_src].mean(axis=0)
    rad_avg = np.where(rad_cnt[:, None] > 0, rad_sum / np.maximum(rad_cnt[:, None], 1.0), def_col)

    base_iris = iris_rgba.copy()
    hy, hx = np.where(hole & inner)
    for k in range(len(hx)):
        y, x = int(hy[k]), int(hx[k])
        dx = (x - icx) / max(1.0, rx)
        dy = (y - icy) / max(1.0, ry)
        r = min(0.999, math.hypot(dx, dy))
        ang = (math.atan2(dy, dx) + math.pi) / (2.0 * math.pi)
        rb = min(n_rad - 1, int(r * n_rad))
        ab = min(n_ang - 1, int(ang * n_ang))
        acc = np.zeros(3, dtype=np.float32)
        wsum = 0.0
        for da in (-2, -1, 0, 1, 2):
            na = (ab + da) % n_ang
            if cell_cnt[rb, na] > 0:
                wt = 1.0 / (1.0 + abs(da))
                acc += (cell_sum[rb, na] / cell_cnt[rb, na]) * wt
                wsum += wt
        if wsum > 0:
            fill = 0.75 * (acc / wsum) + 0.25 * rad_avg[rb]
        else:
            fill = rad_avg[rb]
        base_iris[y, x, :3] = np.clip(fill, 0, 255).astype(np.uint8)

    gloss_rgba = np.zeros_like(iris_rgba)
    gloss_rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    gloss_rgba[..., 3] = np.clip(gloss_soft * 255.0, 0, 255).astype(np.uint8)
    return base_iris, gloss_rgba


# ---------------------------------------------------------------------------
# 4. Surgical 4-Layer Eye Split (sclera, iris, gloss, lash) in 1024 ROI Space
# ---------------------------------------------------------------------------
def split_eye_1k(eyes_1k_rgb: np.ndarray, no_eyes_rgb: np.ndarray, box_roi: tuple[int, int, int, int], side: str):
    """
    Split one Kim Mijung lavender-slate eye inside box_roi using crisp 1K `no_glasses` (eyes)
    vs crisp 1K `no_eyes` (blank socket) + (lum, R-B warmth) separation:
      - sclera (cool/neutral white almond strictly below upper lash -> WebGL2 Stencil mask)
      - iris   (lavender-grey iris + dark pupil with catchlight polar-inpainted)
      - gloss  (independent specular catchlights for Eye Jelly bounce)
      - lash   (crisp dark upper lash arch + double-eyelid crease + outer wing + delicate lower rim)
    """
    x0, y0, x1, y1 = box_roi
    s = eyes_1k_rgb[y0:y1, x0:x1].astype(np.float32)
    b = no_eyes_rgb[y0:y1, x0:x1].astype(np.float32)
    bh, bw = y1 - y0, x1 - x0
    yy, xx = np.mgrid[0:bh, 0:bw]

    r, g, bl = s[..., 0], s[..., 1], s[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * bl
    warmth = r - bl  # peach skin >= +22, neutral sclera in [-10..+14], cool lavender iris <= -4
    dist = np.sqrt(np.sum((s - b) ** 2, axis=-1))

    # Skin-diff alpha inside eye box with smooth border feather
    edge_fade = np.minimum(
        np.minimum(xx / 6.0, (bw - 1 - xx) / 6.0),
        np.minimum(yy / 5.0, (bh - 1 - yy) / 5.0),
    )
    eye_a = np.clip((dist - 14.0) / 28.0, 0.0, 1.0) * np.clip(edge_fade, 0.0, 1.0)
    eye_mask = eye_a > 0.28

    # 1) Detect Kim Mijung's lavender-slate iris strictly inside central eye band
    # Exclude hair near viewer-left border (xx < 18 for L) & outer lash wing
    x_lo_frac = 0.22 if side == "L" else 0.18
    x_hi_frac = 0.80 if side == "L" else 0.78
    central = (xx > bw * x_lo_frac) & (xx < bw * x_hi_frac) & (yy > bh * 0.36) & (yy < bh * 0.84)
    iris_seed = eye_mask & central & (warmth < -3.0) & (lum > 42.0) & (lum < 178.0)
    iy, ix = np.where(iris_seed)
    if len(ix) < 25:
        iris_seed = eye_mask & central & (warmth < 4.0) & (lum < 165.0)
        iy, ix = np.where(iris_seed)
    if len(ix) < 20:
        raise RuntimeError(f"Could not detect iris for eye_{side} inside {box_roi}")

    icx = float(np.median(ix))
    icy = float(np.median(iy))
    # Clamp iris radius to verified Kim Mijung anatomical range in 1024 ROI (~20..26px)
    rx = float(np.clip((np.percentile(ix, 96) - np.percentile(ix, 4)) * 0.54, 18.0, 26.0))
    ry = float(np.clip((np.percentile(iy, 96) - np.percentile(iy, 4)) * 0.62, 16.0, 22.0))
    # Ensure slightly tall-oval full iris behind upper lash so gazing down never shows top cut-off
    ry = max(ry, rx * 0.86)
    iris_r = np.hypot((xx - icx) / (rx * 1.03), (yy - icy) / (ry * 1.04))

    # 2) Crisp Sclera aperture (cool/neutral white strictly below upper lash arch + iris core!)
    # First locate upper lash spine per column so sclera NEVER pokes above the upper eyelash!
    upper_dark = eye_mask & (lum < 95.0) & (yy < icy - ry * 0.05) & (yy > icy - ry * 1.35)
    lash_top_y = np.full(bw, icy - ry * 0.45, dtype=np.float32)
    for col in range(bw):
        ys_c = np.where(upper_dark[:, col])[0]
        if len(ys_c) > 0:
            # Anchor sclera ceiling at the midline of the thick upper lash so lash covers it cleanly
            lash_top_y[col] = float(np.percentile(ys_c, 55))
    # Smooth lash_top_y gently across columns
    if bw >= 9:
        kernel = np.ones(7, dtype=np.float32) / 7.0
        lash_top_y = np.convolve(np.pad(lash_top_y, 3, mode="edge"), kernel, mode="valid")
    below_lash = yy >= (lash_top_y[None, :] - 1.5)

    # Warmth < 18 cleanly rejects ALL warm peach eyelid/cheek blush skin (warmth >= 25)!
    sclera_white = (
        eye_mask
        & below_lash
        & (lum > 170.0)
        & (warmth < 18.0)
        & (yy <= icy + ry * 0.90)
    )
    sclera_seed = sclera_white | (below_lash & (iris_r < 0.94) & (yy <= icy + ry * 0.82))
    # Keep ONLY the main connected almond component so stray bright crease dots never leak in
    sc_tmp = np.zeros((bh, bw, 4), dtype=np.uint8)
    sc_tmp[..., 3] = (sclera_seed * 255).astype(np.uint8)
    sc_tmp = keep_main_strokes(sc_tmp, min_area=40, max_dist_from_main=rx * 2.2)
    sclera_clean = sc_tmp[..., 3] > 128

    # Gentle morphological close + 1px soft AA, re-clamped below upper lash top!
    sm = Image.fromarray((sclera_clean * 255).astype(np.uint8))
    sm = sm.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(1.0))
    sclera_a = (np.asarray(sm, dtype=np.float32) / 255.0) * np.clip((yy - (lash_top_y[None, :] - 3.5)) / 3.0, 0.0, 1.0)
    sclera_a = np.where(sclera_a < 0.16, 0.0, np.clip((sclera_a - 0.16) / 0.64, 0.0, 1.0))

    # Sample crisp sclera white + soft cool upper-lid shadow gradient
    w_samples = s[sclera_white]
    base_white = np.percentile(w_samples, 82, axis=0) if len(w_samples) > 15 else np.array([248.0, 244.0, 248.0])
    top_shade = np.clip((icy - ry * 0.05 - yy) / max(1.0, ry * 0.92), 0.0, 1.0)
    sclera_rgb = np.zeros((bh, bw, 3), dtype=np.float32)
    sclera_rgb[..., 0] = base_white[0] - top_shade * 26.0
    sclera_rgb[..., 1] = base_white[1] - top_shade * 22.0
    sclera_rgb[..., 2] = base_white[2] - top_shade * 12.0

    sclera_sub = np.zeros((bh, bw, 4), dtype=np.uint8)
    sclera_rgb_c = np.clip(sclera_rgb, 0, 255)
    sclera_sub[..., :3] = sclera_rgb_c.astype(np.uint8)
    sclera_sub[..., 3] = np.clip(sclera_a * 255.0, 0, 255).astype(np.uint8)

    # 3) Pure Lash + Crease + Lower Lid Rim layer (drawn ON TOP of sclera + iris!)
    # Strictly dark ink only (zero pale peach skin corners, zero iris-rim fangs!)
    in_aperture = (sclera_a > 0.35) & (yy > icy - ry * 0.45) & (yy < icy + ry * 0.62)
    in_iris_core = (iris_r < 1.08) & (yy > icy - ry * 0.56) & (yy < icy + ry * 0.78)

    dark_ink = np.clip((125.0 - lum) / 52.0, 0.0, 1.0) * eye_a
    crease_ink = np.clip((180.0 - lum) / 58.0, 0.0, 1.0) * np.clip((dist - 16.0) / 34.0, 0.0, 1.0)
    crease_x_fade = np.clip(1.0 - (np.abs(xx - icx) - rx * 1.90) / max(1.0, rx * 0.65), 0.0, 1.0)
    upper_lash = (yy <= icy - ry * 0.14) & (yy >= icy - ry * 1.15) & (~in_iris_core)
    crease_band = (
        (yy < icy - ry * 0.72)
        & (yy >= icy - ry * 1.85)
        & (lum < 174.0)
    )
    outer_wing = (np.abs(xx - icx) > rx * 1.05) & (yy >= icy - ry * 0.85) & (yy <= icy + ry * 0.65) & (~in_aperture) & (~in_iris_core)
    lower_rim = (yy >= icy + ry * 0.45) & (yy <= icy + ry * 1.15) & (lum < 148.0) & (dist > 16.0) & (~in_iris_core)

    lash_a = np.zeros((bh, bw), dtype=np.float32)
    lash_a = np.maximum(lash_a, np.where(upper_lash, dark_ink, 0.0))
    lash_a = np.maximum(lash_a, np.where(outer_wing, dark_ink, 0.0))
    lash_a = np.maximum(lash_a, np.where(crease_band, crease_ink * crease_x_fade * 0.86, 0.0))
    lash_a = np.maximum(lash_a, np.where(lower_rim, dark_ink * 0.88, 0.0))
    # Reject any cool-purple vertical hair sliver touching viewer-left edge of eye_L
    if side == "L":
        hair_sliver = (xx < 12) & (warmth < 2.0) & (lum > 45.0)
        lash_a = np.where(hair_sliver, 0.0, lash_a)
    lash_a = np.where(lash_a < 0.10, 0.0, lash_a)

    lash_sub = np.zeros((bh, bw, 4), dtype=np.uint8)
    lash_sub[..., :3] = np.clip(s, 0, 255).astype(np.uint8)
    lash_sub[..., 3] = np.clip(lash_a * 255.0, 0, 255).astype(np.uint8)
    lash_sub = keep_main_strokes(lash_sub, min_area=18, max_dist_from_main=rx * 3.8)

    # 4) Clean Iris disk + polar gloss split (smooth full dome behind upper lash -> zero horizontal cut when looking down!)
    iris_disk = np.clip(1.0 - (iris_r - 0.84) / 0.18, 0.0, 1.0)
    iris_a = iris_disk * np.maximum(eye_a, (iris_r < 0.84).astype(np.float32))
    iris_rgb = s.copy()
    # Replace dark upper lash overhang inside top of iris disk with authentic shaded lavender-slate iris top
    top_overhang = (iris_r < 0.98) & (yy < icy - ry * 0.14) & ((lum < 74.0) | (warmth > 8.0))
    if np.any(top_overhang):
        upper_iris_px = iris_rgb[(iris_r < 0.82) & (yy >= icy - ry * 0.20) & (yy < icy + ry * 0.15) & (lum >= 74.0) & (lum < 170.0) & (warmth < 4.0)]
        fill_col = np.median(upper_iris_px, axis=0) if len(upper_iris_px) > 10 else np.array([96.0, 92.0, 120.0])
        # Slightly darker top rim for natural upper-lid shadow gradient
        iris_rgb[top_overhang] = fill_col * 0.86
    bot_overhang = (iris_r < 0.98) & (yy > icy + ry * 0.45) & (warmth > 10.0)
    if np.any(bot_overhang):
        lower_iris_px = iris_rgb[(iris_r < 0.84) & (yy > icy) & (warmth < 4.0) & (lum > 70.0)]
        fill_col = np.median(lower_iris_px, axis=0) if len(lower_iris_px) > 10 else np.array([128.0, 122.0, 148.0])
        iris_rgb[bot_overhang] = fill_col

    iris_sub = np.zeros((bh, bw, 4), dtype=np.uint8)
    iris_sub[..., :3] = np.clip(iris_rgb, 0, 255).astype(np.uint8)
    iris_sub[..., 3] = np.clip(np.where(iris_a < 0.06, 0.0, iris_a) * 255.0, 0, 255).astype(np.uint8)

    iris_clean_sub, gloss_sub = extract_iris_gloss_polar(iris_sub, icx, icy, rx, ry)

    def to_1024(sub):
        full = np.zeros((ROI_SIZE, ROI_SIZE, 4), dtype=np.uint8)
        full[y0:y1, x0:x1] = sub
        return full

    center_u = (ROI_X0 + (x0 + icx) / ROI_SCALE) / FULL_W
    center_v = (ROI_Y0 + (y0 + icy) / ROI_SCALE) / FULL_H
    rx_u = (rx / ROI_SCALE) / FULL_W
    ry_v = (ry / ROI_SCALE) / FULL_H

    return {
        "sclera": to_1024(sclera_sub),
        "iris": to_1024(iris_clean_sub),
        "gloss": to_1024(gloss_sub),
        "lash": to_1024(lash_sub),
        "center_uv": [round(center_u, 6), round(center_v, 6)],
        "radius_uv": [round(rx_u, 6), round(ry_v, 6)],
    }


# ---------------------------------------------------------------------------
# 5. Half-Rim Glasses Extraction (crisp 1K no_eyes vs no_glasses, eyes excluded!)
# ---------------------------------------------------------------------------
def extract_glasses_1k(
    glasses_1k_rgb: np.ndarray,
    no_glasses_rgb: np.ndarray,
    box_roi: tuple[int, int, int, int],
    eye_exclude_mask_1024: np.ndarray,
):
    """
    Extract pure silver half-rim glasses by diffing crisp 1K `no_eyes` (has glasses, no eyes)
    against crisp 1K `no_glasses` (has eyes, no glasses), explicitly excluding eye regions!
    """
    x0, y0, x1, y1 = box_roi
    s = glasses_1k_rgb[y0:y1, x0:x1].astype(np.float32)
    b = no_glasses_rgb[y0:y1, x0:x1].astype(np.float32)
    excl = eye_exclude_mask_1024[y0:y1, x0:x1]
    bh, bw = y1 - y0, x1 - x0
    yy, xx = np.mgrid[0:bh, 0:bw]

    dist = np.sqrt(np.sum((s - b) ** 2, axis=-1))
    # Metallic silver/grey rim is darker & less warm-saturated than bare peach cheek skin
    lum_s = 0.299 * s[..., 0] + 0.587 * s[..., 1] + 0.114 * s[..., 2]
    lum_b = 0.299 * b[..., 0] + 0.587 * b[..., 1] + 0.114 * b[..., 2]
    darker = np.clip((lum_b - lum_s + 6.0) / 24.0, 0.0, 1.0)

    edge_fade = np.minimum(
        np.minimum(xx / 8.0, (bw - 1 - xx) / 8.0),
        np.minimum(yy / 6.0, (bh - 1 - yy) / 6.0),
    )
    a = np.clip((dist - 16.0) / 30.0, 0.0, 1.0) * darker * np.clip(edge_fade, 0.0, 1.0)
    a = np.where(excl, 0.0, a)
    a = np.where(a < 0.08, 0.0, a)

    sub = np.zeros((bh, bw, 4), dtype=np.uint8)
    sub[..., :3] = np.clip(s, 0, 255).astype(np.uint8)
    sub[..., 3] = np.clip(a * 255.0, 0, 255).astype(np.uint8)
    # Continuous half-rim glasses frame is one big connected silhouette; reject tiny stray hair/ear ticks (< 180px)
    sub = keep_main_strokes(sub, min_area=180, max_dist_from_main=bw * 0.55)

    full = np.zeros((ROI_SIZE, ROI_SIZE, 4), dtype=np.uint8)
    full[y0:y1, x0:x1] = sub
    return full


# ---------------------------------------------------------------------------
# 6. Build Clean Head Base + 3-Panel 5x Diff QA Sheet
# ---------------------------------------------------------------------------
def alpha_over(dst_rgb: np.ndarray, fg_rgba: np.ndarray) -> np.ndarray:
    a = (fg_rgba[..., 3:4].astype(np.float32)) / 255.0
    fg = fg_rgba[..., :3].astype(np.float32)
    return fg * a + dst_rgb * (1.0 - a)


def build_qa_sheets(orig_1024: np.ndarray, head_base_1024: np.ndarray, layers: list[tuple[str, np.ndarray]]):
    # Composite layers back-to-front over head_base_1024 (on white bg)
    comp = head_base_1024.copy()
    for _, layer in layers:
        comp = alpha_over(comp, layer)

    # Crop central face region for crisp 3-panel inspection
    fx0, fy0, fx1, fy1 = 220, 260, 804, 844
    o_crop = np.clip(orig_1024[fy0:fy1, fx0:fx1], 0, 255).astype(np.uint8)
    c_crop = np.clip(comp[fy0:fy1, fx0:fx1], 0, 255).astype(np.uint8)
    diff = np.abs(orig_1024[fy0:fy1, fx0:fx1] - comp[fy0:fy1, fx0:fx1])
    diff_5x = np.clip(diff.mean(axis=2) * 5.0, 0, 255)

    # Heat colormap (black -> deep purple -> crimson -> yellow-white)
    heat = np.zeros((diff_5x.shape[0], diff_5x.shape[1], 3), dtype=np.uint8)
    heat[..., 0] = np.clip(diff_5x * 1.4, 0, 255).astype(np.uint8)
    heat[..., 1] = np.clip((diff_5x - 95.0) * 1.6, 0, 255).astype(np.uint8)
    heat[..., 2] = np.clip((diff_5x - 190.0) * 2.5 + np.minimum(diff_5x, 70.0) * 0.6, 0, 255).astype(np.uint8)

    pw, ph = o_crop.shape[1], o_crop.shape[0]
    pad = 16
    sheet = Image.new("RGB", (pw * 3 + pad * 4, ph + 56), (34, 24, 28))
    sheet.paste(Image.fromarray(o_crop), (pad, 40))
    sheet.paste(Image.fromarray(c_crop), (pw + pad * 2, 40))
    sheet.paste(Image.fromarray(heat), (pw * 2 + pad * 3, 40))

    draw = ImageDraw.Draw(sheet)
    mean_err = float(diff.mean())
    p99_err = float(np.percentile(diff.mean(axis=2), 99))
    draw.text((pad, 12), "1. Original 1K Head ROI", fill=(237, 227, 231))
    draw.text((pw + pad * 2, 12), "2. Rest Composite (All Layers)", fill=(237, 227, 231))
    draw.text(
        (pw * 2 + pad * 3, 12),
        f"3. 5x Diff Heatmap (mean={mean_err:.2f}, p99={p99_err:.1f})",
        fill=(255, 190, 170),
    )
    qa_path = WORK_DIR / "qa_head_v2_verify.png"
    sheet.save(qa_path)

    # Also build parts checkerboard contact sheet
    tile = 220
    cols = 4
    rows = math.ceil(len(layers) / cols)
    board = Image.new("RGB", (cols * tile, rows * (tile + 24)), (48, 38, 44))
    bdraw = ImageDraw.Draw(board)
    for idx, (name, arr) in enumerate(layers):
        r, c = divmod(idx, cols)
        ys, xs = np.where(arr[..., 3] > 8)
        if len(xs) == 0:
            continue
        x0, y0 = max(0, int(xs.min()) - 8), max(0, int(ys.min()) - 8)
        x1, y1 = min(ROI_SIZE, int(xs.max()) + 9), min(ROI_SIZE, int(ys.max()) + 9)
        crop = Image.fromarray(arr[y0:y1, x0:x1], "RGBA")
        # Checkerboard bg
        chk = Image.new("RGBA", (tile - 12, tile - 12), (210, 205, 212, 255))
        cd = ImageDraw.Draw(chk)
        for yy in range(0, chk.height, 16):
            for xx in range(0, chk.width, 16):
                if ((xx // 16) + (yy // 16)) % 2 == 1:
                    cd.rectangle([xx, yy, xx + 15, yy + 15], fill=(175, 168, 178, 255))
        crop.thumbnail((tile - 24, tile - 24), Image.Resampling.LANCZOS)
        ox = (chk.width - crop.width) // 2
        oy = (chk.height - crop.height) // 2
        chk.alpha_composite(crop, (ox, oy))
        board.paste(chk.convert("RGB"), (c * tile + 6, r * (tile + 24) + 22))
        bdraw.text((c * tile + 10, r * (tile + 24) + 4), name, fill=(237, 227, 231))
    parts_qa_path = WORK_DIR / "qa_head_v2_parts.png"
    board.save(parts_qa_path)
    return qa_path, parts_qa_path, {"mean_abs_diff": round(mean_err, 3), "p99_diff": round(p99_err, 2)}


def main():
    parser = argparse.ArgumentParser(description="Extract TouchMe Head v2 eye & glasses layers with 5x diff QA")
    parser.add_argument("--prep", action="store_true", help="Only generate flow_head_input_1024.png")
    args = parser.parse_args()

    input_path = WORK_DIR / "flow_head_input_1024.png"
    if args.prep or not input_path.exists():
        prepare_flow_input()
        if args.prep:
            return

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    orig_1024 = np.asarray(Image.open(input_path).convert("RGB"), dtype=np.float32)

    eye_l_roi = full_box_to_roi(EYE_L_FULL)
    eye_r_roi = full_box_to_roi(EYE_R_FULL)
    glasses_roi = full_box_to_roi(GLASSES_FULL)

    # 1. Load and subpixel-align Flow outputs
    p_no_eyes = find_input_image("flow_01_no_eyes")
    p_no_glasses = find_input_image("flow_02_no_glasses")

    print(f"[align] Aligning {p_no_eyes.name} ...")
    no_eyes_raw, meta_ne = align_flow_to_ref(orig_1024, Image.open(p_no_eyes), [eye_l_roi, eye_r_roi])
    print("  ->", meta_ne)

    print(f"[align] Aligning {p_no_glasses.name} ...")
    no_glasses_raw, meta_ng = align_flow_to_ref(orig_1024, Image.open(p_no_glasses), [glasses_roi])
    print("  ->", meta_ng)

    # Local cheek/forehead skin ring for gentle color harmonization
    ring = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
    ring[360:435, 390:630] = True  # forehead skin
    ring[585:645, 395:465] = True  # left lower cheek
    ring[585:645, 555:625] = True  # right lower cheek
    no_eyes_1024 = color_match_local(no_eyes_raw, orig_1024, ring)
    no_glasses_1024 = color_match_local(no_glasses_raw, orig_1024, ring)

    # Save aligned debug images
    Image.fromarray(no_eyes_1024.astype(np.uint8)).save(WORK_DIR / "aligned_01_no_eyes.png")
    Image.fromarray(no_glasses_1024.astype(np.uint8)).save(WORK_DIR / "aligned_02_no_glasses.png")

    # 2. Extract Left & Right 4-layer Eyes using crisp 1K pair (no_glasses vs no_eyes!)
    print("[split] Extracting 4-layer left & right eyes (sclera/iris/gloss/lash) from crisp 1K pair ...")
    eye_l = split_eye_1k(no_glasses_1024, no_eyes_1024, eye_l_roi, "L")
    eye_r = split_eye_1k(no_glasses_1024, no_eyes_1024, eye_r_roi, "R")

    # Build eye exclusion mask so glasses extraction NEVER picks up eyes/lashes
    eye_excl = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
    for e_dict in (eye_l, eye_r):
        u_alpha = np.maximum.reduce([e_dict["sclera"][..., 3], e_dict["iris"][..., 3], e_dict["lash"][..., 3]])
        dil_e = np.asarray(Image.fromarray(u_alpha).filter(ImageFilter.MaxFilter(11))) > 16
        eye_excl |= dil_e

    # 3. Extract Independent Half-Rim Glasses from crisp 1K pair (no_eyes vs no_glasses, eyes excluded!)
    print("[split] Extracting half-rim glasses layer from crisp 1K pair ...")
    glasses_1024 = extract_glasses_1k(no_eyes_1024, no_glasses_1024, glasses_roi, eye_excl)

    # 4. Compose Clean Head Base in 1024 ROI space (original pixels everywhere EXCEPT patched eye sockets & glasses)
    head_base_1024 = orig_1024.copy()

    # Patch eye sockets cleanly from no_eyes_1024 where eye diff is active (feathered mask)
    eye_patch_mask = np.zeros((ROI_SIZE, ROI_SIZE), dtype=np.float32)
    for e_dict in (eye_l, eye_r):
        union = np.maximum.reduce([
            e_dict["sclera"][..., 3],
            e_dict["iris"][..., 3],
            e_dict["lash"][..., 3],
        ]).astype(np.float32) / 255.0
        dil = np.asarray(
            Image.fromarray((np.clip(union * 255, 0, 255)).astype(np.uint8))
            .filter(ImageFilter.MaxFilter(7))
            .filter(ImageFilter.GaussianBlur(2.0)),
            dtype=np.float32,
        ) / 255.0
        eye_patch_mask = np.maximum(eye_patch_mask, np.clip(dil * 1.25, 0.0, 1.0))

    # Patch glasses zone cleanly from no_glasses_1024 where glasses alpha is active
    gl_dil = np.asarray(
        Image.fromarray(glasses_1024[..., 3]).filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(2.0)),
        dtype=np.float32,
    ) / 255.0
    gl_patch_mask = np.clip(gl_dil * 1.25, 0.0, 1.0)

    # Apply glasses patch first, then eye socket patch (so eye sockets stay 100% skin)
    head_base_1024 = head_base_1024 * (1.0 - gl_patch_mask[..., None]) + no_glasses_1024 * gl_patch_mask[..., None]
    head_base_1024 = head_base_1024 * (1.0 - eye_patch_mask[..., None]) + no_eyes_1024 * eye_patch_mask[..., None]

    # Map head_base_1024 back into exact 756x1344 head_full.png silhouette (0px alpha preservation!)
    head_full = np.asarray(Image.open(PARTS_DIR / "head_full.png").convert("RGBA"))
    head_base_full = head_full.copy()
    patch_256 = np.asarray(
        Image.fromarray(np.clip(head_base_1024, 0, 255).astype(np.uint8)).resize((256, 256), Image.Resampling.LANCZOS)
    )
    # Only replace interior pixels where original head_full has solid alpha
    roi_alpha = head_base_full[ROI_Y0:ROI_Y1, ROI_X0:ROI_X1, 3] > 20
    sub_full = head_base_full[ROI_Y0:ROI_Y1, ROI_X0:ROI_X1]
    sub_full[..., :3] = np.where(roi_alpha[..., None], patch_256, sub_full[..., :3])
    head_base_full[ROI_Y0:ROI_Y1, ROI_X0:ROI_X1] = sub_full
    Image.fromarray(head_base_full).save(OUT_DIR / "head_base.png")

    # 5. Save tight-cropped 2x-HD facial layers & rig manifest
    manifest = {
        "full_size": [FULL_W, FULL_H],
        "roi_box_full": [ROI_X0, ROI_Y0, ROI_X1, ROI_Y1],
        "alignment": {"no_eyes": meta_ne, "no_glasses": meta_ng},
        "eyes": {
            "L": {"center_uv": eye_l["center_uv"], "radius_uv": eye_l["radius_uv"]},
            "R": {"center_uv": eye_r["center_uv"], "radius_uv": eye_r["radius_uv"]},
        },
        "parts": {},
    }
    save_specs = [
        ("eye_L_sclera", eye_l["sclera"]),
        ("eye_R_sclera", eye_r["sclera"]),
        ("eye_L_iris", eye_l["iris"]),
        ("eye_R_iris", eye_r["iris"]),
        ("eye_L_gloss", eye_l["gloss"]),
        ("eye_R_gloss", eye_r["gloss"]),
        ("eye_L_lash", eye_l["lash"]),
        ("eye_R_lash", eye_r["lash"]),
        ("glasses", glasses_1024),
    ]
    for key, arr in save_specs:
        if np.any(arr[..., 3] > 8):
            manifest["parts"][key] = save_tight_part_roi(arr, f"{key}.png", pad=8, downscale=2)
        else:
            print(f"[warn] Layer {key} had empty alpha and was skipped.")

    # 6. Build 3-panel 5x Diff QA sheet
    qa_path, parts_qa_path, qa_metrics = build_qa_sheets(orig_1024, head_base_1024, save_specs)
    manifest["qa"] = qa_metrics
    manifest_path = OUT_DIR / "head_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== Head v2 Extraction Complete ===")
    print("Manifest:", manifest_path)
    print("QA 3-Panel (5x Diff):", qa_path, qa_metrics)
    print("QA Parts Contact Sheet:", parts_qa_path)


if __name__ == "__main__":
    main()
