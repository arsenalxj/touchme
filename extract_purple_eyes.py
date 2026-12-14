#!/usr/bin/env python3
"""
TouchMe Purple Poses Head v2 — 1K AI-Diff Tilted-Coordinate 4-Layer Eye + Blink Extractor
and Micro-Artifact Cleaner for #08 Deep Purple Gown (purple_sofa, purple_kneel, purple_floor).

Reads:
  - purple_v2_work/p{3,4,5}_face_ref.png
  - purple_v2_work/p{3,4,5}_face_no_eyes.jpg
  - purple_v2_work/p{3,4,5}_face_eyes_closed.jpg
  - purple_v2_work/orig_purple_{sofa,kneel,floor}_head.png
  - purple_v2_work/orig_purple_sofa_feet_fg.png
  - purple_v2_work/rois_meta.json
  - parts/purple_poses_manifest.json

Writes:
  - parts/purple_{sofa,kneel,floor}_head.png        (eyeless clean head bases + kneel hair/ear fix)
  - parts/purple_sofa_feet_fg.png                   (ankle spike cleaned)
  - parts/purple_eyes/{pose}_eye_{L,R}_{sclera,iris,gloss,lash}.png
  - parts/purple_eyes/{pose}_blink.png              (tight-cropped zero-ghosting closed-eye layer)
  - parts/purple_poses_manifest.json                (updated with eyes_v2 + cheek_L/R_uv)
  - purple_v2_work/qa_eyes_{pose}.png               (5x diff & layer inspection sheets)
"""
import json
import math
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
WORK_DIR = ROOT / "purple_v2_work"
PARTS_DIR = ROOT / "parts"
EYES_OUT_DIR = PARTS_DIR / "purple_eyes"
ROI_SIZE = 1024

POSE_SPECS = [
    ("p3", "purple_sofa", 900, 1200),
    ("p4", "purple_kneel", 756, 1344),
    ("p5", "purple_floor", 756, 1344),
]


# ---------------------------------------------------------------------------
# Helpers: Alignment, Color Match, RGB Bleed, Connected Components
# ---------------------------------------------------------------------------
def warp_image_affine(img_rgb: np.ndarray, s: float, rdeg: float, dx: float, dy: float) -> np.ndarray:
    h, w = img_rgb.shape[:2]
    cx, cy = w * 0.5, h * 0.5
    rad = math.radians(rdeg)
    cs, sn = math.cos(rad), math.sin(rad)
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


def align_1k_to_ref(ref_rgb: np.ndarray, src_img: Image.Image, ignore_mask: np.ndarray) -> tuple[np.ndarray, dict]:
    src = np.asarray(src_img.convert("RGB").resize((ROI_SIZE, ROI_SIZE), Image.Resampling.LANCZOS), dtype=np.float32)
    non_white = np.max(255.0 - ref_rgb, axis=2) > 16.0
    anchor = non_white & (~ignore_mask)

    # Coarse 1/4-res gradient phase correlation
    ds = 4
    ref_g = np.mean(ref_rgb[::ds, ::ds], axis=2)
    src_g = np.mean(src[::ds, ::ds], axis=2)
    anc_ds = anchor[::ds, ::ds].astype(np.float32)

    def grad_mag(g):
        gx = np.zeros_like(g)
        gy = np.zeros_like(g)
        gx[:, 1:-1] = g[:, 2:] - g[:, :-2]
        gy[1:-1, :] = g[2:, :] - g[:-2, :]
        return np.hypot(gx, gy)

    rg = grad_mag(ref_g) * anc_ds
    sg = grad_mag(src_g) * anc_ds
    F1 = np.fft.rfft2(rg)
    F2 = np.fft.rfft2(sg)
    R = F1 * np.conj(F2)
    R /= np.maximum(np.abs(R), 1e-6)
    cc = np.fft.irfft2(R, s=rg.shape)
    py, px = np.unravel_index(np.argmax(cc), cc.shape)
    if py > rg.shape[0] // 2:
        py -= rg.shape[0]
    if px > rg.shape[1] // 2:
        px -= rg.shape[1]
    dx0, dy0 = float(px * ds), float(py * ds)
    if abs(dx0) > 24 or abs(dy0) > 24:
        dx0, dy0 = 0.0, 0.0

    # Downsampled 2x truncated-L1 coordinate descent
    ref_h = ref_rgb[::2, ::2]
    anc_h = anchor[::2, ::2]
    src_h = src[::2, ::2]

    def eval_loss(s, rdeg, dx, dy):
        w_img = warp_image_affine(src_h, s, rdeg, dx * 0.5, dy * 0.5)
        diff = np.mean(np.abs(w_img - ref_h), axis=2)
        return float(np.mean(np.minimum(diff[anc_h], 32.0)))

    best_s, best_r, best_dx, best_dy = 1.0, 0.0, dx0, dy0
    best_loss = eval_loss(best_s, best_r, best_dx, best_dy)
    # Also test (1, 0, 0, 0) directly in case FFT jumped
    l0 = eval_loss(1.0, 0.0, 0.0, 0.0)
    if l0 < best_loss:
        best_s, best_r, best_dx, best_dy, best_loss = 1.0, 0.0, 0.0, 0.0, l0

    schedules = [
        (0.012, 0.6, 2.0),
        (0.004, 0.2, 0.8),
        (0.0015, 0.08, 0.30),
        (0.0005, 0.03, 0.10),
    ]
    for step_s, step_r, step_t in schedules:
        improved = True
        iters = 0
        while improved and iters < 6:
            improved = False
            iters += 1
            for cand in (
                (best_s, best_r, best_dx + step_t, best_dy),
                (best_s, best_r, best_dx - step_t, best_dy),
                (best_s, best_r, best_dx, best_dy + step_t),
                (best_s, best_r, best_dx, best_dy - step_t),
                (best_s + step_s, best_r, best_dx, best_dy),
                (best_s - step_s, best_r, best_dx, best_dy),
                (best_s, best_r + step_r, best_dx, best_dy),
                (best_s, best_r - step_r, best_dx, best_dy),
            ):
                if not (0.95 <= cand[0] <= 1.05 and -2.5 <= cand[1] <= 2.5):
                    continue
                l = eval_loss(*cand)
                if l + 1e-5 < best_loss:
                    best_s, best_r, best_dx, best_dy = cand
                    best_loss = l
                    improved = True

    aligned = warp_image_affine(src, best_s, best_r, best_dx, best_dy)
    stats = {
        "scale": round(best_s, 5),
        "rot_deg": round(best_r, 4),
        "dx_px": round(best_dx, 2),
        "dy_px": round(best_dy, 2),
        "anchor_l1": round(best_loss, 3),
    }
    return aligned, stats


def color_match_local(src_rgb: np.ndarray, ref_rgb: np.ndarray, ring_mask: np.ndarray, max_delta: float = 16.0) -> np.ndarray:
    if ring_mask.sum() < 50:
        return src_rgb.copy()
    delta = np.median(ref_rgb[ring_mask] - src_rgb[ring_mask], axis=0)
    delta = np.clip(delta, -max_delta, max_delta)
    return np.clip(src_rgb + delta[None, None, :], 0.0, 255.0)


def bleed_rgb_into_transparent(rgba: np.ndarray, passes: int = 8) -> np.ndarray:
    out = rgba.copy()
    rgb = out[..., :3].astype(np.float32)
    a = out[..., 3]
    valid = a > 12
    for _ in range(passes):
        if np.all(valid):
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros(a.shape, dtype=np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                sy0, sy1 = max(0, -dy), a.shape[0] - max(0, dy)
                sx0, sx1 = max(0, -dx), a.shape[1] - max(0, dx)
                ty0, ty1 = max(0, dy), a.shape[0] - max(0, -dy)
                tx0, tx1 = max(0, dx), a.shape[1] - max(0, -dx)
                vm = valid[sy0:sy1, sx0:sx1]
                acc[ty0:ty1, tx0:tx1] += rgb[sy0:sy1, sx0:sx1] * vm[..., None]
                cnt[ty0:ty1, tx0:tx1] += vm.astype(np.float32)
        fill = (~valid) & (cnt > 0)
        if not np.any(fill):
            break
        rgb[fill] = acc[fill] / cnt[fill, None]
        valid[fill] = True
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    return out


def keep_main_strokes(rgba: np.ndarray, min_area: int = 24, max_dist_from_main: float = 160.0, alpha_thresh: int = 20) -> np.ndarray:
    out = rgba.copy()
    mask = out[..., 3] > alpha_thresh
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
                q = deque([(r, c)])
                visited[r, c] = True
                pts = []
                while q:
                    cr, cc = q.popleft()
                    pts.append((cr, cc))
                    for dr in (-1, 0, 1):
                        for dc in (-1, 0, 1):
                            nr, nc = cr + dr, cc + dc
                            if 0 <= nr < sh and 0 <= nc < sw and sub[nr, nc] and not visited[nr, nc]:
                                visited[nr, nc] = True
                                q.append((nr, nc))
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


# ---------------------------------------------------------------------------
# Polar Iris Gloss Split (same proven algorithm as Head v2, scaled for 1K eyes)
# ---------------------------------------------------------------------------
def extract_iris_gloss_polar(iris_rgba: np.ndarray, ux: np.ndarray, vy: np.ndarray, rx: float, ry: float):
    rgb = iris_rgba[..., :3].astype(np.float32)
    a = iris_rgba[..., 3].astype(np.float32) / 255.0
    lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    cmax = np.max(rgb, axis=2)
    cmin = np.min(rgb, axis=2)
    sat = (cmax - cmin) / np.maximum(cmax, 1.0)

    rnorm = np.hypot(ux / max(1.0, rx), vy / max(1.0, ry))
    inner = (a > 0.35) & (rnorm < 0.88)
    inner_lums = lum[inner]
    if len(inner_lums) < 30:
        return iris_rgba.copy(), np.zeros_like(iris_rgba)

    p88 = float(np.percentile(inner_lums, 88))
    gloss_thresh = max(168.0, min(215.0, p88 + 14.0))
    gloss_mask = inner & (lum > gloss_thresh) & (sat < 0.28)
    frac = gloss_mask.sum() / max(1, inner.sum())
    if gloss_mask.sum() < 6 or frac > 0.16:
        return iris_rgba.copy(), np.zeros_like(iris_rgba)

    gloss_soft = np.clip((lum - (gloss_thresh - 14.0)) / 30.0, 0.0, 1.0) * inner.astype(np.float32)
    gloss_soft = np.where(gloss_soft < 0.08, 0.0, gloss_soft)
    hole = np.array(Image.fromarray((gloss_mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 128

    n_rad, n_ang = 18, 24
    rad_sum = np.zeros((n_rad, 3), dtype=np.float32)
    rad_cnt = np.zeros(n_rad, dtype=np.float32)
    cell_sum = np.zeros((n_rad, n_ang, 3), dtype=np.float32)
    cell_cnt = np.zeros((n_rad, n_ang), dtype=np.float32)

    valid_src = inner & (~hole)
    vy_i, vx_i = np.where(valid_src)
    if len(vx_i) < 20:
        return iris_rgba.copy(), np.zeros_like(iris_rgba)

    vdx = ux[vy_i, vx_i] / max(1.0, rx)
    vdy = vy[vy_i, vx_i] / max(1.0, ry)
    vr = np.clip(np.hypot(vdx, vdy), 0.0, 0.999)
    vang = (np.arctan2(vdy, vdx) + math.pi) / (2.0 * math.pi)
    vrb = np.clip((vr * n_rad).astype(int), 0, n_rad - 1)
    vab = np.clip((vang * n_ang).astype(int), 0, n_ang - 1)
    for k in range(len(vx_i)):
        col = rgb[vy_i[k], vx_i[k]]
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
        dx = ux[y, x] / max(1.0, rx)
        dy = vy[y, x] / max(1.0, ry)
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
        fill = (0.75 * (acc / wsum) + 0.25 * rad_avg[rb]) if wsum > 0 else rad_avg[rb]
        base_iris[y, x, :3] = np.clip(fill, 0, 255).astype(np.uint8)

    gloss_rgba = np.zeros_like(iris_rgba)
    gloss_rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    gloss_rgba[..., 3] = np.clip(gloss_soft * 255.0, 0, 255).astype(np.uint8)
    return base_iris, gloss_rgba


# ---------------------------------------------------------------------------
# Tilted-Coordinate 4-Layer Eye Split (sclera, iris, gloss, lash) in 1024 ROI
# ---------------------------------------------------------------------------
def split_tilted_eye_1k(
    ref_rgb: np.ndarray,
    no_eyes_rgb: np.ndarray,
    box_roi: tuple[int, int, int, int],
    tilt_rad: float,
    est_center_roi: tuple[float, float],
    side: str,
):
    x0, y0, x1, y1 = box_roi
    s = ref_rgb[y0:y1, x0:x1].astype(np.float32)
    b = no_eyes_rgb[y0:y1, x0:x1].astype(np.float32)
    bh, bw = y1 - y0, x1 - x0
    yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32)

    r, g, bl = s[..., 0], s[..., 1], s[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * bl
    warmth = r - bl
    b_lum = 0.299 * b[..., 0] + 0.587 * b[..., 1] + 0.114 * b[..., 2]
    b_warmth = b[..., 0] - b[..., 2]
    # Existing purple bangs/hair strands preserved on no_eyes_rgb (dark & cool on base skin!)
    base_is_hair = (b_lum < 155.0) & (b_warmth < 14.0)
    dist = np.sqrt(np.sum((s - b) ** 2, axis=-1))

    edge_fade = np.minimum(
        np.minimum(xx / 10.0, (bw - 1 - xx) / 10.0),
        np.minimum(yy / 10.0, (bh - 1 - yy) / 10.0),
    )
    eye_a = np.clip((dist - 12.0) / 26.0, 0.0, 1.0) * np.clip(edge_fade, 0.0, 1.0)
    eye_mask = (eye_a > 0.28) & (~base_is_hair)

    cT, sT = math.cos(tilt_rad), math.sin(tilt_rad)
    ecx0 = est_center_roi[0] - x0
    ecy0 = est_center_roi[1] - y0
    ux0 = (xx - ecx0) * cT + (yy - ecy0) * sT
    vy0 = -(xx - ecx0) * sT + (yy - ecy0) * cT

    # 1) Anchor strictly on bright sclera white first -> 100% immune to side-bangs purple hair!
    sclera_anchor = eye_mask & (lum > 180.0) & (warmth < 16.0) & (np.abs(ux0) < 95.0) & (np.abs(vy0) < 42.0)
    if sclera_anchor.sum() > 40:
        sy_a, sx_a = np.where(sclera_anchor)
        sc_u_lo, sc_u_hi = float(np.percentile(ux0[sy_a, sx_a], 3)), float(np.percentile(ux0[sy_a, sx_a], 97))
        sc_v_mid = float(np.median(vy0[sy_a, sx_a]))
        # Iris MUST lie strictly inside the horizontal span of sclera white and vertically near sclera midline!
        iris_win = (ux0 > sc_u_lo + 2.0) & (ux0 < sc_u_hi - 2.0) & (vy0 > sc_v_mid - 26.0) & (vy0 < sc_v_mid + 26.0)
    else:
        iris_win = (np.abs(ux0) < 55.0) & (np.abs(vy0) < 28.0)

    iris_seed = eye_mask & iris_win & (warmth < -3.0) & (lum > 35.0) & (lum < 176.0)
    iy, ix = np.where(iris_seed)
    if len(ix) < 35:
        iris_seed = eye_mask & iris_win & (warmth < 4.0) & (lum < 165.0)
        iy, ix = np.where(iris_seed)
    if len(ix) < 25:
        raise RuntimeError(f"Could not detect iris for eye_{side} in {box_roi}")

    # Keep only main connected iris cluster so stray cool pixels cannot inflate radius
    ir_tmp = np.zeros((bh, bw, 4), dtype=np.uint8)
    ir_tmp[..., 3] = (iris_seed * 255).astype(np.uint8)
    ir_tmp = keep_main_strokes(ir_tmp, min_area=30, max_dist_from_main=38.0)
    iy, ix = np.where(ir_tmp[..., 3] > 128)

    icx = float(np.median(ix))
    icy = float(np.median(iy))
    ux = (xx - icx) * cT + (yy - icy) * sT
    vy = -(xx - icx) * sT + (yy - icy) * cT

    iux = ux[iy, ix]
    ivy = vy[iy, ix]
    # Include the full dark limbal ring around the lavender iris so iris looks crisp & complete!
    rx = float(np.clip((np.percentile(iux, 97) - np.percentile(iux, 3)) * 0.58, 25.0, 42.0))
    vis_ry = float(np.clip((np.percentile(ivy, 97) - np.percentile(ivy, 3)) * 0.60, 17.0, 35.0))
    ry = max(vis_ry, rx * 0.90)
    iris_bot_vy = float(np.percentile(ivy, 97))
    dome_vy_off = iris_bot_vy - ry * 0.96
    ux_d = ux
    vy_d = vy - dome_vy_off
    iris_r = np.hypot(ux_d / (rx * 1.04), vy_d / (ry * 1.04))

    # 2) Trace BOTH exact upper eyelid inner edge AND exact lower eyelid inner rim per tilted ux column!
    u_min, u_max = int(math.floor(ux.min())), int(math.ceil(ux.max()))
    n_bins = max(8, u_max - u_min + 1)
    u_idx = np.clip(np.round(ux - u_min).astype(int), 0, n_bins - 1)

    upper_dark = eye_mask & (lum < 98.0) & (vy < -2.0) & (vy > -52.0)
    # Full eyeball interior (sclera white + iris + limbal ring)
    eyeball_px = eye_mask & (
        ((lum > 152.0) & (warmth < 20.0))
        | ((warmth < 6.0) & (lum > 30.0) & (iris_r < 1.12))
    ) & (vy > -38.0) & (vy < 42.0) & (np.abs(ux) < rx * 3.1)

    bin_top = np.full(n_bins, -14.0, dtype=np.float32)
    bin_bot = np.full(n_bins, 14.0, dtype=np.float32)
    has_top = np.zeros(n_bins, dtype=bool)
    has_bot = np.zeros(n_bins, dtype=bool)
    for b_i in range(n_bins):
        m_u = upper_dark & (u_idx == b_i)
        if np.any(m_u):
            # Midline of thick upper lash -> lash cleanly covers sclera ceiling
            bin_top[b_i] = float(np.percentile(vy[m_u], 58))
            has_top[b_i] = True
        m_e = eyeball_px & (u_idx == b_i)
        if np.any(m_e):
            bin_bot[b_i] = float(np.percentile(vy[m_e], 97)) + 0.8
            has_bot[b_i] = True

    idx_all = np.arange(n_bins)
    if np.any(has_top):
        bin_top = np.interp(idx_all, idx_all[has_top], bin_top[has_top]).astype(np.float32)
    if np.any(has_bot):
        bin_bot = np.interp(idx_all, idx_all[has_bot], bin_bot[has_bot]).astype(np.float32)
    if n_bins >= 11:
        k_sm = np.ones(9, dtype=np.float32) / 9.0
        bin_top = np.convolve(np.pad(bin_top, 4, mode="edge"), k_sm, mode="valid")
        bin_bot = np.convolve(np.pad(bin_bot, 4, mode="edge"), k_sm, mode="valid")

    lash_top_vy = bin_top[u_idx]
    lid_bot_vy = bin_bot[u_idx]
    in_slit = (vy >= lash_top_vy - 1.0) & (vy <= lid_bot_vy + 0.5)

    # Solid, continuous almond Sclera: find exact left/right horizontal extent of eyeball pixels
    # and fill EVERY column inside [lash_top_vy, lid_bot_vy] cleanly so limbal ring NEVER carves gaps!
    sclera_white = eye_mask & in_slit & (lum > 152.0) & (warmth < 20.0) & (np.abs(ux) < rx * 3.1)
    eb_in_slit = eyeball_px & in_slit
    eb_tmp = np.zeros((bh, bw, 4), dtype=np.uint8)
    eb_tmp[..., 3] = (eb_in_slit * 255).astype(np.uint8)
    eb_tmp = keep_main_strokes(eb_tmp, min_area=40, max_dist_from_main=rx * 2.8)
    eb_clean = eb_tmp[..., 3] > 128

    # Per-column continuous fill between top and bottom of eb_clean (bridges limbal ring & catchlight seamlessly!)
    sclera_filled = eb_clean.copy()
    ey_pts, ex_pts = np.where(eb_clean)
    if len(ex_pts) > 30:
        u_eb = ux[ey_pts, ex_pts]
        u_lo_slit = float(np.percentile(u_eb, 1))
        u_hi_slit = float(np.percentile(u_eb, 99))
        # Taper softly at inner/outer eye corners
        u_span_half = max(12.0, (u_hi_slit - u_lo_slit) * 0.5)
        u_mid_slit = (u_lo_slit + u_hi_slit) * 0.5
        corner_t = np.clip(1.0 - np.abs(ux - u_mid_slit) / u_span_half, 0.0, 1.0)
        # Fill full almond aperture continuously across the iris + limbal ring
        in_almond = (ux >= u_lo_slit) & (ux <= u_hi_slit) & (vy >= lash_top_vy - 0.5) & (vy <= lid_bot_vy) & (corner_t > 0.04)
        # Exclude hair-covered regions at corners so bangs remain cleanly in front of eye corner!
        sclera_filled = (eb_clean | in_almond) & (~base_is_hair)

    # Smooth morphological close + gentle AA, clamped strictly between upper and lower eyelids!
    sm = Image.fromarray((sclera_filled * 255).astype(np.uint8))
    sm = sm.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(1.0))
    sclera_a = (
        (np.asarray(sm, dtype=np.float32) / 255.0)
        * np.clip((vy - (lash_top_vy - 2.0)) / 3.0, 0.0, 1.0)
        * np.clip((lid_bot_vy + 1.8 - vy) / 2.2, 0.0, 1.0)
    )
    sclera_a = np.where(sclera_a < 0.14, 0.0, np.clip((sclera_a - 0.14) / 0.68, 0.0, 1.0))

    w_samples = s[sclera_white]
    base_white = np.percentile(w_samples, 68, axis=0) if len(w_samples) > 25 else np.array([236.0, 232.0, 238.0])
    slit_h = np.maximum(8.0, lid_bot_vy - lash_top_vy)
    top_shade = np.clip(1.0 - (vy - lash_top_vy) / (slit_h * 0.65), 0.0, 1.0)
    # Natural spherical eyeball AO toward inner/outer corners so sclera blends like hand-drawn manhwa!
    if len(ex_pts) > 30:
        corner_ao = np.clip((np.abs(ux - u_mid_slit) / max(12.0, u_span_half) - 0.55) / 0.45, 0.0, 1.0) ** 1.4
    else:
        corner_ao = np.zeros_like(top_shade)
    sclera_rgb = np.zeros((bh, bw, 3), dtype=np.float32)
    sclera_rgb[..., 0] = base_white[0] - top_shade * 42.0 - corner_ao * 26.0
    sclera_rgb[..., 1] = base_white[1] - top_shade * 36.0 - corner_ao * 24.0
    sclera_rgb[..., 2] = base_white[2] - top_shade * 22.0 - corner_ao * 16.0

    sclera_sub = np.zeros((bh, bw, 4), dtype=np.uint8)
    sclera_sub[..., :3] = np.clip(sclera_rgb, 0, 255).astype(np.uint8)
    sclera_sub[..., 3] = np.clip(sclera_a * 255.0, 0, 255).astype(np.uint8)

    # 3) Clean Iris disk: 100% AUTHENTIC pixels in visible slit; smoothly extend ONLY hidden upper dome!
    iris_disk = np.clip(1.0 - (iris_r - 0.88) / 0.14, 0.0, 1.0)
    iris_a = iris_disk
    iris_rgb = s.copy()

    # Only pixels ABOVE the upper lash inner edge (hidden at rest, revealed only when looking down)
    # get column-matched vertical color extension from just below the lash line!
    hidden_top = (iris_r < 1.04) & (vy < lash_top_vy + 1.5)
    if np.any(hidden_top):
        hy_t, hx_t = np.where(hidden_top)
        for k in range(len(hx_t)):
            py_i, px_i = int(hy_t[k]), int(hx_t[k])
            col_u = u_idx[py_i, px_i]
            m_src = (
                (np.abs(u_idx - col_u) <= 3)
                & (vy >= lash_top_vy + 2.5)
                & (vy <= lash_top_vy + 11.0)
                & (iris_r < 0.96)
                & (warmth < 12.0)
            )
            if np.any(m_src):
                col_fill = np.median(s[m_src], axis=0) * 0.90
            else:
                col_fill = np.array([86.0, 80.0, 112.0], dtype=np.float32)
            iris_rgb[py_i, px_i] = col_fill

    # Also protect bottom rim if dome extends 1-2px below lid_bot_vy
    hidden_bot = (iris_r < 1.04) & (vy > lid_bot_vy - 0.5) & ((warmth > 12.0) | (lum > 180.0))
    if np.any(hidden_bot):
        m_low = (iris_r < 0.92) & (vy <= lid_bot_vy - 1.5) & (vy >= lid_bot_vy - 10.0) & (warmth < 8.0)
        low_fill = np.median(s[m_low], axis=0) if np.any(m_low) else np.array([124.0, 116.0, 146.0], dtype=np.float32)
        iris_rgb[hidden_bot] = low_fill

    iris_sub = np.zeros((bh, bw, 4), dtype=np.uint8)
    iris_sub[..., :3] = np.clip(iris_rgb, 0, 255).astype(np.uint8)
    iris_sub[..., 3] = np.clip(np.where(iris_a < 0.06, 0.0, iris_a) * 255.0, 0, 255).astype(np.uint8)

    iris_clean_sub, gloss_sub = extract_iris_gloss_polar(iris_sub, ux_d, vy_d, rx, ry)

    # 4) Crisp Lash + Double-Eyelid Crease + Subtle Eyeshadow + Lower Rim (STRICTLY outside sclera!)
    inside_eye_open = (sclera_a > 0.35) & (vy > lash_top_vy + 2.5) & (vy < lid_bot_vy - 1.5)

    dark_ink = np.clip((142.0 - lum) / 60.0, 0.0, 1.0) * eye_a
    crease_a = np.clip((dist - 8.0) / 26.0, 0.0, 1.0) * eye_a
    crease_x_fade = np.clip(1.0 - (np.abs(ux) - rx * 2.55) / max(1.0, rx * 0.95), 0.0, 1.0)

    upper_lash = (vy <= lash_top_vy + 4.0) & (vy >= lash_top_vy - 30.0)
    crease_band = (vy < lash_top_vy - 1.0) & (vy >= lash_top_vy - 58.0)
    outer_wing = (np.abs(ux) > rx * 1.10) & (vy >= lash_top_vy - 20.0) & (vy <= lid_bot_vy + 12.0)
    lower_rim = (vy >= lid_bot_vy - 2.0) & (vy <= lid_bot_vy + 20.0) & (np.abs(ux) < rx * 2.7) & (dist > 9.0)

    lash_a = np.zeros((bh, bw), dtype=np.float32)
    lash_a = np.maximum(lash_a, np.where(upper_lash, np.maximum(dark_ink, crease_a * 0.94), 0.0))
    lash_a = np.maximum(lash_a, np.where(outer_wing, np.maximum(dark_ink, crease_a * 0.85), 0.0))
    lash_a = np.maximum(lash_a, np.where(crease_band, crease_a * crease_x_fade * 0.96, 0.0))
    lash_a = np.maximum(lash_a, np.where(lower_rim, np.maximum(dark_ink * 0.95, crease_a * 0.88), 0.0))

    # Zero out open eyeball interior AND existing purple bangs hair!
    lash_a = np.where(inside_eye_open | base_is_hair, 0.0, lash_a)
    lash_a = np.where(lash_a < 0.07, 0.0, lash_a)

    lash_sub = np.zeros((bh, bw, 4), dtype=np.uint8)
    lash_sub[..., :3] = np.clip(s, 0, 255).astype(np.uint8)
    lash_sub[..., 3] = np.clip(lash_a * 255.0, 0, 255).astype(np.uint8)
    lash_sub = keep_main_strokes(lash_sub, min_area=18, max_dist_from_main=rx * 4.5)

    def to_1024(sub):
        full = np.zeros((ROI_SIZE, ROI_SIZE, 4), dtype=np.uint8)
        full[y0:y1, x0:x1] = sub
        return full

    sc_ys, sc_xs = np.where(sclera_a > 0.35)
    sc_v_span = float(np.percentile(vy[sc_ys, sc_xs], 95) - np.percentile(vy[sc_ys, sc_xs], 5)) if len(sc_xs) > 20 else ry * 1.1
    sc_u_span = float(np.percentile(ux[sc_ys, sc_xs], 97) - np.percentile(ux[sc_ys, sc_xs], 3)) if len(sc_xs) > 20 else rx * 3.0

    print(f"    eye_{side}: center=({x0+icx:.1f},{y0+icy:.1f}) r=({rx:.1f},{ry:.1f}) aperture=({sc_u_span:.1f}x{sc_v_span:.1f}) gloss_px={(gloss_sub[...,3]>20).sum()}")

    return {
        "sclera": to_1024(sclera_sub),
        "iris": to_1024(iris_clean_sub),
        "gloss": to_1024(gloss_sub),
        "lash": to_1024(lash_sub),
        "icx_roi": x0 + icx,
        "icy_roi": y0 + icy,
        "rx_roi": rx,
        "ry_roi": ry,
        "aperture_w_roi": sc_u_span,
        "aperture_h_roi": sc_v_span,
    }


def extract_blink_patch_1k(closed_rgb: np.ndarray, no_eyes_rgb: np.ndarray, boxes: list[tuple[int, int, int, int]]) -> np.ndarray:
    """
    Extract pure zero-ghosting closed-eye lashes + soft eyelid creases by diffing aligned
    `eyes_closed` against `no_eyes` strictly inside both eye boxes.
    """
    out = np.zeros((ROI_SIZE, ROI_SIZE, 4), dtype=np.uint8)
    for (x0, y0, x1, y1) in boxes:
        c = closed_rgb[y0:y1, x0:x1].astype(np.float32)
        b = no_eyes_rgb[y0:y1, x0:x1].astype(np.float32)
        bh, bw = y1 - y0, x1 - x0
        yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32)
        dist = np.sqrt(np.sum((c - b) ** 2, axis=-1))
        edge_fade = np.minimum(
            np.minimum(xx / 10.0, (bw - 1 - xx) / 10.0),
            np.minimum(yy / 10.0, (bh - 1 - yy) / 10.0),
        )
        # Smoothly capture dark lash line + soft warm/plum eyelid shading, completely transparent on matching skin
        lum = 0.299 * c[..., 0] + 0.587 * c[..., 1] + 0.114 * c[..., 2]
        a_diff = np.clip((dist - 10.0) / 28.0, 0.0, 1.0)
        # Boost solid ink opacity so closed eyelash is 100% crisp
        a_ink = np.clip((135.0 - lum) / 55.0, 0.0, 1.0) * np.clip((dist - 8.0) / 16.0, 0.0, 1.0)
        a = np.maximum(a_diff, a_ink) * np.clip(edge_fade, 0.0, 1.0)
        a = np.where(a < 0.05, 0.0, a)
        sub = np.zeros((bh, bw, 4), dtype=np.uint8)
        sub[..., :3] = np.clip(c, 0, 255).astype(np.uint8)
        sub[..., 3] = np.clip(a * 255.0, 0, 255).astype(np.uint8)
        sub = keep_main_strokes(sub, min_area=18, max_dist_from_main=220.0, alpha_thresh=16)
        out[y0:y1, x0:x1] = np.maximum(out[y0:y1, x0:x1], sub)
    return out


def roi_px_to_uv(rx: float, ry: float, rinfo: dict) -> tuple[float, float]:
    sx = rinfo["x0"] + (rx / ROI_SIZE) * rinfo["size"]
    sy = rinfo["y0"] + (ry / ROI_SIZE) * rinfo["size"]
    return sx / rinfo["src_w"], sy / rinfo["src_h"]


def uv_to_roi_px(u: float, v: float, rinfo: dict) -> tuple[float, float]:
    sx = u * rinfo["src_w"]
    sy = v * rinfo["src_h"]
    rx = (sx - rinfo["x0"]) / rinfo["size"] * ROI_SIZE
    ry = (sy - rinfo["y0"]) / rinfo["size"] * ROI_SIZE
    return rx, ry


def save_tight_eye_part(arr_1024: np.ndarray, out_name: str, rinfo: dict, pad: int = 10, downscale: int = 2) -> dict:
    ys, xs = np.where(arr_1024[..., 3] > 6)
    if len(xs) == 0:
        raise RuntimeError(f"Empty alpha for {out_name}")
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
    im.save(EYES_OUT_DIR / out_name, optimize=True)
    u0, v0 = roi_px_to_uv(x0, y0, rinfo)
    u1, v1 = roi_px_to_uv(x1, y1, rinfo)
    return {
        "file": f"purple_eyes/{out_name}",
        "uv_bounds": [round(u0, 6), round(v0, 6), round(u1, 6), round(v1, 6)],
        "png_size": [im.width, im.height],
    }


def patch_eyeless_onto_head(
    orig_head_rgba: np.ndarray,
    ref_1k: np.ndarray,
    no_eyes_1k: np.ndarray,
    rinfo: dict,
    eye_boxes_roi: list[tuple[int, int, int, int]],
) -> np.ndarray:
    """
    Seamlessly replace ONLY the eye socket pixels on orig_head_rgba with aligned/color-matched
    no_eyes_1k, keeping 100% of original hair, face outline, earrings, and alpha untouched!
    """
    th, tw = orig_head_rgba.shape[:2]
    # Build soft socket blend mask in 1024 ROI space strictly around actual diff pixels
    diff = np.sqrt(np.sum((ref_1k - no_eyes_1k) ** 2, axis=-1))
    sock = np.zeros((ROI_SIZE, ROI_SIZE), dtype=np.float32)
    for (x0, y0, x1, y1) in eye_boxes_roi:
        sub_d = diff[y0:y1, x0:x1] > 14.0
        # Dilate generously to cover soft lower lash shadow & eyelid crease, then feather smoothly
        m_im = Image.fromarray((sub_d * 255).astype(np.uint8))
        m_im = m_im.filter(ImageFilter.MaxFilter(19)).filter(ImageFilter.GaussianBlur(7.0))
        sub_w = np.asarray(m_im, dtype=np.float32) / 255.0
        # Zero out border of box to prevent any hard rectangular seam
        bh, bw = y1 - y0, x1 - x0
        yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32)
        ef = np.clip(np.minimum(np.minimum(xx / 12.0, (bw - 1 - xx) / 12.0), np.minimum(yy / 12.0, (bh - 1 - yy) / 12.0)), 0.0, 1.0)
        sock[y0:y1, x0:x1] = np.maximum(sock[y0:y1, x0:x1], sub_w * ef)

    # Map 1024 ROI -> target head image coords
    tx0 = int(round(rinfo["x0"] / rinfo["src_w"] * tw))
    ty0 = int(round(rinfo["y0"] / rinfo["src_h"] * th))
    tx1 = int(round((rinfo["x0"] + rinfo["size"]) / rinfo["src_w"] * tw))
    ty1 = int(round((rinfo["y0"] + rinfo["size"]) / rinfo["src_h"] * th))
    rw, rh = tx1 - tx0, ty1 - ty0

    ne_tgt = np.asarray(
        Image.fromarray(np.clip(no_eyes_1k, 0, 255).astype(np.uint8)).resize((rw, rh), Image.Resampling.LANCZOS),
        dtype=np.float32,
    )
    mask_tgt = np.asarray(
        Image.fromarray(np.clip(sock * 255.0, 0, 255).astype(np.uint8)).resize((rw, rh), Image.Resampling.LANCZOS),
        dtype=np.float32,
    ) / 255.0

    out = orig_head_rgba.copy()
    cy0, cy1 = max(0, ty0), min(th, ty1)
    cx0, cx1 = max(0, tx0), min(tw, tx1)
    sy0, sy1 = cy0 - ty0, cy1 - ty0
    sx0, sx1 = cx0 - tx0, cx1 - tx0

    dst_rgb = out[cy0:cy1, cx0:cx1, :3].astype(np.float32)
    dst_a = out[cy0:cy1, cx0:cx1, 3].astype(np.float32) / 255.0
    w = mask_tgt[sy0:sy1, sx0:sx1] * np.clip((dst_a - 0.5) / 0.5, 0.0, 1.0)
    blended = dst_rgb * (1.0 - w[..., None]) + ne_tgt[sy0:sy1, sx0:sx1] * w[..., None]
    out[cy0:cy1, cx0:cx1, :3] = np.clip(blended, 0, 255).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------
# Micro-Artifact Cleaners (verified by pixel measurement)
# ---------------------------------------------------------------------------
def clean_kneel_head_artifacts(rgba: np.ndarray) -> np.ndarray:
    """Remove floating isolated right hair fragment (110px) and tiny white sliver on upper right ear rim."""
    out = rgba.copy()
    alpha = out[..., 3] > 20
    H, W = alpha.shape
    vis = np.zeros_like(alpha)
    comps = []
    for y in range(H):
        for x in range(W):
            if alpha[y, x] and not vis[y, x]:
                q = deque([(y, x)])
                vis[y, x] = True
                pts = []
                while q:
                    cy, cx = q.popleft()
                    pts.append((cy, cx))
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < H and 0 <= nx < W and alpha[ny, nx] and not vis[ny, nx]:
                                vis[ny, nx] = True
                                q.append((ny, nx))
                comps.append(pts)
    comps.sort(key=len, reverse=True)
    # Keep only the main head component; erase detached floating stray hair island(s)
    keep = np.zeros((H, W), dtype=bool)
    for r, c in comps[0]:
        keep[r, c] = True
    keep_dil = np.array(Image.fromarray((keep * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 128
    out[~keep_dil] = 0
    return bleed_rgb_into_transparent(out, passes=3)


def clean_sofa_feet_spike(rgba: np.ndarray) -> np.ndarray:
    """Trim the 4px stray beige protrusion on viewer-left outer ankle edge (x < 656, y in 753..763)."""
    out = rgba.copy()
    H, W = out.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    # Smooth linear boundary connecting (654, 753) to (657, 763)
    cut_x = 654.0 + (yy - 753.0) * (3.0 / 10.0)
    spike = (yy >= 752) & (yy <= 764) & (xx < cut_x)
    out[spike] = 0
    return bleed_rgb_into_transparent(out, passes=3)


def alpha_over(dst_rgb: np.ndarray, src_rgba: np.ndarray) -> np.ndarray:
    a = src_rgba[..., 3:4].astype(np.float32) / 255.0
    return dst_rgb * (1.0 - a) + src_rgba[..., :3].astype(np.float32) * a


def make_checker(h: int, w: int, cell: int = 8) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    c = ((yy // cell + xx // cell) % 2 == 0)
    bg = np.zeros((h, w, 3), dtype=np.float32)
    bg[c] = [215, 210, 222]
    bg[~c] = [175, 168, 184]
    return bg


def build_qa_sheet(
    pose: str,
    ref_1k: np.ndarray,
    no_eyes_1k: np.ndarray,
    res_L: dict,
    res_R: dict,
    blink_1k: np.ndarray,
    eye_boxes: list[tuple[int, int, int, int]],
):
    # Reconstruct open-eye composite on top of no_eyes_1k
    comp = no_eyes_1k.copy()
    for res in (res_L, res_R):
        # Sclera -> Iris clipped by Sclera alpha -> Gloss clipped by Sclera alpha -> Lash
        sc_a = res["sclera"][..., 3:4].astype(np.float32) / 255.0
        comp = alpha_over(comp, res["sclera"])
        ir = res["iris"].copy()
        ir[..., 3] = np.clip(ir[..., 3].astype(np.float32) * sc_a[..., 0], 0, 255).astype(np.uint8)
        comp = alpha_over(comp, ir)
        gl = res["gloss"].copy()
        gl[..., 3] = np.clip(gl[..., 3].astype(np.float32) * sc_a[..., 0], 0, 255).astype(np.uint8)
        comp = alpha_over(comp, gl)
        comp = alpha_over(comp, res["lash"])

    comp_blink = alpha_over(no_eyes_1k.copy(), blink_1k)

    # Crop around both eyes for crisp close-up inspection
    x0 = max(0, min(b[0] for b in eye_boxes) - 30)
    y0 = max(0, min(b[1] for b in eye_boxes) - 30)
    x1 = min(ROI_SIZE, max(b[2] for b in eye_boxes) + 30)
    y1 = min(ROI_SIZE, max(b[3] for b in eye_boxes) + 30)

    diff5 = np.clip(np.abs(ref_1k[y0:y1, x0:x1] - comp[y0:y1, x0:x1]) * 5.0, 0, 255)
    mean_diff = float(np.mean(np.abs(ref_1k[y0:y1, x0:x1] - comp[y0:y1, x0:x1])))

    def to_panel(arr_rgb, w=420, h=220):
        im = Image.fromarray(np.clip(arr_rgb, 0, 255).astype(np.uint8))
        im.thumbnail((w, h), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (w, h), (28, 22, 32))
        canvas.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
        return canvas

    def rgba_on_checker(arr_rgba):
        sub = arr_rgba[y0:y1, x0:x1]
        bg = make_checker(sub.shape[0], sub.shape[1])
        return alpha_over(bg, sub)

    sclera_both = np.maximum(res_L["sclera"], res_R["sclera"])
    iris_both = np.maximum(res_L["iris"], res_R["iris"])
    gloss_both = np.maximum(res_L["gloss"], res_R["gloss"])
    lash_both = np.maximum(res_L["lash"], res_R["lash"])

    panels = [
        ("1. Original 1K", ref_1k[y0:y1, x0:x1]),
        (f"2. Rest Composite (MAE={mean_diff:.2f})", comp[y0:y1, x0:x1]),
        ("3. 5x Diff Heatmap", diff5),
        ("4. Closed Blink Composite", comp_blink[y0:y1, x0:x1]),
        ("5. Sclera (Stencil)", rgba_on_checker(sclera_both)),
        ("6. Iris (Polar Inpainted)", rgba_on_checker(iris_both)),
        ("7. Eye Jelly Gloss", rgba_on_checker(gloss_both)),
        ("8. Lashes & Crease", rgba_on_checker(lash_both)),
    ]
    pw, ph = 420, 220
    sheet = Image.new("RGB", (pw * 2, ph * 4), (24, 18, 28))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, arr) in enumerate(panels):
        c = idx % 2
        r = idx // 2
        p_im = to_panel(arr, pw, ph)
        sheet.paste(p_im, (c * pw, r * ph))
        draw.rectangle([c * pw + 4, r * ph + 4, c * pw + 260, r * ph + 24], fill=(38, 22, 46))
        draw.text((c * pw + 10, r * ph + 8), f"{pose} | {label}", fill=(255, 255, 255))
    out_p = WORK_DIR / f"qa_eyes_{pose}.png"
    sheet.save(out_p)
    return mean_diff, out_p


def main():
    EYES_OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = PARTS_DIR / "purple_poses_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rois = json.loads((WORK_DIR / "rois_meta.json").read_text(encoding="utf-8"))

    for tag, pose, tgt_w, tgt_h in POSE_SPECS:
        print(f"\n=== Processing {pose} ({tag}) ===")
        cfg = manifest[pose]
        rinfo = rois[f"{tag}_face"]
        tilt = float(cfg["head_tilt_rad"])

        ref_1k = np.asarray(Image.open(WORK_DIR / f"{tag}_face_ref.png").convert("RGB"), dtype=np.float32)
        ne_img = Image.open(WORK_DIR / f"{tag}_face_no_eyes.jpg").convert("RGB")
        cl_img = Image.open(WORK_DIR / f"{tag}_face_eyes_closed.jpg").convert("RGB")

        # Estimate eye boxes from initial rough diff around manifest eye centers
        lx_est, ly_est = uv_to_roi_px(*cfg["eye_L_uv"], rinfo)
        rx_est, ry_est = uv_to_roi_px(*cfg["eye_R_uv"], rinfo)
        rough_ne = np.asarray(ne_img.resize((ROI_SIZE, ROI_SIZE), Image.Resampling.LANCZOS), dtype=np.float32)
        rough_diff = np.sqrt(np.sum((ref_1k - rough_ne) ** 2, axis=-1))

        eye_boxes = []
        ignore_mask = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
        for cx, cy in ((lx_est, ly_est), (rx_est, ry_est)):
            sx0, sx1 = max(0, int(cx - 145)), min(ROI_SIZE, int(cx + 145))
            sy0, sy1 = max(0, int(cy - 105)), min(ROI_SIZE, int(cy + 105))
            ys, xs = np.where(rough_diff[sy0:sy1, sx0:sx1] > 30.0)
            bx0 = max(0, sx0 + int(xs.min()) - 28)
            by0 = max(0, sy0 + int(ys.min()) - 28)
            bx1 = min(ROI_SIZE, sx0 + int(xs.max()) + 29)
            by1 = min(ROI_SIZE, sy0 + int(ys.max()) + 29)
            eye_boxes.append((bx0, by0, bx1, by1))
            ignore_mask[by0:by1, bx0:bx1] = True

        # Prevent overlap between left and right eye boxes (split cleanly at nose bridge midpoint)
        if eye_boxes[0][2] > eye_boxes[1][0]:
            mid_x = int(round((eye_boxes[0][2] + eye_boxes[1][0]) * 0.5))
            eye_boxes[0] = (eye_boxes[0][0], eye_boxes[0][1], mid_x, eye_boxes[0][3])
            eye_boxes[1] = (mid_x, eye_boxes[1][1], eye_boxes[1][2], eye_boxes[1][3])

        # 1) Subpixel align no_eyes & eyes_closed onto ref_1k
        ne_aligned, ne_stats = align_1k_to_ref(ref_1k, ne_img, ignore_mask)
        cl_aligned, cl_stats = align_1k_to_ref(ref_1k, cl_img, ignore_mask)
        print(f"  align no_eyes:     {ne_stats}")
        print(f"  align eyes_closed: {cl_stats}")

        # Local skin ring color match right outside both eye boxes
        dil_ign = np.array(Image.fromarray((ignore_mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(41))) > 128
        skin_ring = dil_ign & (~ignore_mask) & (np.max(255.0 - ref_1k, axis=2) > 15.0)
        # Keep only warm peach skin pixels in ring (reject purple hair)
        ring_warm = (ref_1k[..., 0] - ref_1k[..., 2]) > 14.0
        ring_mask = skin_ring & ring_warm
        ne_matched = color_match_local(ne_aligned, ref_1k, ring_mask)
        cl_matched = color_match_local(cl_aligned, ref_1k, ring_mask)

        # 2) Split both eyes into sclera / iris / gloss / lash
        res_L = split_tilted_eye_1k(ref_1k, ne_matched, eye_boxes[0], tilt, (lx_est, ly_est), "L")
        res_R = split_tilted_eye_1k(ref_1k, ne_matched, eye_boxes[1], tilt, (rx_est, ry_est), "R")

        # 3) Extract tight closed-eye blink layer
        blink_1k = extract_blink_patch_1k(cl_matched, ne_matched, eye_boxes)

        # 4) Save tight-cropped 2x HD eye parts
        parts_meta = {}
        for side, res in (("L", res_L), ("R", res_R)):
            for layer in ("sclera", "iris", "gloss", "lash"):
                key = f"eye_{side}_{layer}"
                parts_meta[key] = save_tight_eye_part(res[layer], f"{pose}_{key}.png", rinfo, pad=8, downscale=2)
        parts_meta["blink"] = save_tight_eye_part(blink_1k, f"{pose}_blink.png", rinfo, pad=8, downscale=2)

        # 5) Patch eyeless sockets onto original transparent head & fix micro-artifacts
        orig_head = np.asarray(Image.open(WORK_DIR / f"orig_{pose}_head.png").convert("RGBA"))
        eyeless_head = patch_eyeless_onto_head(orig_head, ref_1k, ne_matched, rinfo, eye_boxes)
        if pose == "purple_kneel":
            eyeless_head = clean_kneel_head_artifacts(eyeless_head)
        Image.fromarray(eyeless_head, "RGBA").save(PARTS_DIR / f"{pose}_head.png", optimize=True)

        # 6) Save QA 5x diff + layer inspection sheet
        mae, qa_path = build_qa_sheet(pose, ref_1k, ne_matched, res_L, res_R, blink_1k, eye_boxes)
        print(f"  QA rest composite MAE={mae:.2f} -> {qa_path}")

        # 7) Update manifest with exact measured eye centers, radii, aperture spans, and cheek blush centers
        uL, vL = roi_px_to_uv(res_L["icx_roi"], res_L["icy_roi"], rinfo)
        uR, vR = roi_px_to_uv(res_R["icx_roi"], res_R["icy_roi"], rinfo)
        uL_rad = (res_L["rx_roi"] / ROI_SIZE) * rinfo["size"] / rinfo["src_w"]
        vL_rad = (res_L["ry_roi"] / ROI_SIZE) * rinfo["size"] / rinfo["src_h"]
        uR_rad = (res_R["rx_roi"] / ROI_SIZE) * rinfo["size"] / rinfo["src_w"]
        vR_rad = (res_R["ry_roi"] / ROI_SIZE) * rinfo["size"] / rinfo["src_h"]
        apH_L = (res_L["aperture_h_roi"] / ROI_SIZE) * rinfo["size"] / rinfo["src_h"]
        apH_R = (res_R["aperture_h_roi"] / ROI_SIZE) * rinfo["size"] / rinfo["src_h"]
        apW_L = (res_L["aperture_w_roi"] / ROI_SIZE) * rinfo["size"] / rinfo["src_w"]
        apW_R = (res_R["aperture_w_roi"] / ROI_SIZE) * rinfo["size"] / rinfo["src_w"]

        # Anatomical cheek blush centers: directly below each eye along face-down axis (-sin(tilt), cos(tilt))
        aspect = float(cfg["aspect"])
        cT, sT = math.cos(tilt), math.sin(tilt)
        cheek_drop = 0.025  # face-down offset in normalized V space
        cL_u = uL + (-cheek_drop * sT) / aspect
        cL_v = vL + (cheek_drop * cT)
        cR_u = uR + (-cheek_drop * sT) / aspect
        cR_v = vR + (cheek_drop * cT)

        cfg["eye_L_uv"] = [round(uL, 6), round(vL, 6)]
        cfg["eye_R_uv"] = [round(uR, 6), round(vR, 6)]
        cfg["cheek_L_uv"] = [round(cL_u, 6), round(cL_v, 6)]
        cfg["cheek_R_uv"] = [round(cR_u, 6), round(cR_v, 6)]
        cfg["eyes_v2"] = {
            "L": {
                "center_uv": [round(uL, 6), round(vL, 6)],
                "radius_uv": [round(uL_rad, 6), round(vL_rad, 6)],
                "aperture_uv": [round(apW_L, 6), round(apH_L, 6)],
            },
            "R": {
                "center_uv": [round(uR, 6), round(vR, 6)],
                "radius_uv": [round(uR_rad, 6), round(vR_rad, 6)],
                "aperture_uv": [round(apW_R, 6), round(apH_R, 6)],
            },
            "parts": parts_meta,
            "qa": {"rest_mae": round(mae, 3), "align_no_eyes": ne_stats, "align_closed": cl_stats},
        }

    # Clean sofa feet outer ankle spike from original backup
    orig_feet = np.asarray(Image.open(WORK_DIR / "orig_purple_sofa_feet_fg.png").convert("RGBA"))
    clean_feet = clean_sofa_feet_spike(orig_feet)
    Image.fromarray(clean_feet, "RGBA").save(PARTS_DIR / "purple_sofa_feet_fg.png", optimize=True)
    print("\nCleaned purple_sofa_feet_fg.png ankle spike.")

    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Updated {manifest_path}")


if __name__ == "__main__":
    main()
