import json
import math
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
SRC_DIR = ROOT / "outfit_candidates" / "poses_v7_routeB"
WORK_DIR = ROOT / "purple_v2_work"
OUT_DIR = ROOT / "parts"

ROI_SIZE = 1024


def smoothstep_np(edge0, edge1, x):
    denom = edge1 - edge0
    denom = np.where(np.abs(denom) < 1e-6, np.where(denom >= 0, 1e-6, -1e-6), denom)
    t = np.clip((x - edge0) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# ---------------------------------------------------------------------------
# 1. Subpixel Scale + Rotation + Translation Alignment (from extract_head_v2.py)
# ---------------------------------------------------------------------------
def warp_image_affine(img_rgb: np.ndarray, s: float, rdeg: float, dx: float, dy: float) -> np.ndarray:
    h, w = img_rgb.shape[:2]
    cx, cy = w * 0.5, h * 0.5
    rad = math.radians(rdeg)
    cs, sn = math.cos(rad), math.sin(rad)
    A, B = cs / s, sn / s
    C, D = -sn / s, cs / s
    tx, ty = cx + dx, cy + dy
    coef = (A, B, cx - (A * tx + B * ty), C, D, cy - (C * tx + D * ty))
    pil = Image.fromarray(np.clip(img_rgb, 0, 255).astype(np.uint8))
    warped = pil.transform((w, h), Image.Transform.AFFINE, coef, Image.Resampling.BICUBIC)
    return np.asarray(warped, dtype=np.float32)


def align_roi_to_ref(ref_rgb: np.ndarray, src_img: Image.Image, anchor_mask: np.ndarray) -> tuple[np.ndarray, dict]:
    """Align a 1024x1024 AI edit back onto ref_rgb using masked gradient-FFT + 8-stage truncated-L1 descent."""
    src_resized = src_img.convert("RGB").resize((ROI_SIZE, ROI_SIZE), Image.Resampling.LANCZOS)
    src = np.asarray(src_resized, dtype=np.float32)

    # Coarse 1/4-res gradient phase correlation on masked anchor region
    down = 4
    am_sm = anchor_mask[::down, ::down].astype(np.float32)
    r_sm = ref_rgb[::down, ::down].mean(axis=2)
    s_sm = src[::down, ::down].mean(axis=2)
    gr = np.hypot(np.diff(r_sm, axis=1, prepend=r_sm[:, :1]), np.diff(r_sm, axis=0, prepend=r_sm[:1, :])) * am_sm
    gs = np.hypot(np.diff(s_sm, axis=1, prepend=s_sm[:, :1]), np.diff(s_sm, axis=0, prepend=s_sm[:1, :])) * am_sm
    fr = np.fft.rfft2(gr)
    fs = np.fft.rfft2(gs)
    cross = fr * np.conj(fs)
    cross /= np.maximum(np.abs(cross), 1e-8)
    corr = np.fft.irfft2(cross, s=gr.shape)
    hh, ww = corr.shape
    iy, ix = np.unravel_index(np.argmax(corr), corr.shape)
    dy0 = float(iy if iy <= hh // 2 else iy - hh) * down
    dx0 = float(ix if ix <= ww // 2 else ix - ww) * down
    if abs(dx0) > 48 or abs(dy0) > 48:
        dx0, dy0 = 0.0, 0.0

    grad_full = np.hypot(
        np.diff(ref_rgb.mean(axis=2), axis=1, prepend=ref_rgb[:, :1].mean(axis=2)),
        np.diff(ref_rgb.mean(axis=2), axis=0, prepend=ref_rgb[:1, :].mean(axis=2)),
    )
    edge_anchor = anchor_mask & (grad_full > 10.0)
    ys_e, xs_e = np.where(edge_anchor)
    ys_a, xs_a = np.where(anchor_mask)
    rng = np.random.default_rng(42)
    n_e = min(5500, len(xs_e))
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


def color_match_local(src_rgb: np.ndarray, ref_rgb: np.ndarray, ring_mask: np.ndarray, max_delta=18.0) -> np.ndarray:
    if ring_mask.sum() < 40:
        return src_rgb
    out = src_rgb.copy()
    for ch in range(3):
        s_med = float(np.median(src_rgb[..., ch][ring_mask]))
        r_med = float(np.median(ref_rgb[..., ch][ring_mask]))
        delta = np.clip(r_med - s_med, -max_delta, max_delta)
        out[..., ch] = np.clip(out[..., ch] + delta, 0.0, 255.0)
    return out


# ---------------------------------------------------------------------------
# 2. Background Flood-Fill & Alpha-Bleeding Helpers
# ---------------------------------------------------------------------------
def flood_bg_mask(rgb, thresh=22.0, interior_seeds=(), shadow_luma=224.0, shadow_sat=14.0):
    h, w, _ = rgb.shape
    dist = np.max(255.0 - rgb, axis=2)
    sat = np.max(rgb, axis=2) - np.min(rgb, axis=2)
    luma = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    is_bg_cand = (dist < thresh) | ((luma > shadow_luma) & (sat < shadow_sat))

    bg = np.zeros((h, w), dtype=bool)
    q = deque()

    for x in range(w):
        if is_bg_cand[0, x] and not bg[0, x]:
            bg[0, x] = True
            q.append((0, x))
        if is_bg_cand[h - 1, x] and not bg[h - 1, x]:
            bg[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_bg_cand[y, 0] and not bg[y, 0]:
            bg[y, 0] = True
            q.append((y, 0))
        if is_bg_cand[y, w - 1] and not bg[y, w - 1]:
            bg[y, w - 1] = True
            q.append((y, w - 1))

    for su, sv in interior_seeds:
        cx = int(round(su * w))
        cy = int(round(sv * h))
        for dy in range(-6, 7):
            for dx in range(-6, 7):
                sy, sx = cy + dy, cx + dx
                if 0 <= sy < h and 0 <= sx < w and dist[sy, sx] < 24.0 and not bg[sy, sx]:
                    bg[sy, sx] = True
                    q.append((sy, sx))

    while q:
        y, x = q.popleft()
        if y > 0 and not bg[y - 1, x] and is_bg_cand[y - 1, x]:
            bg[y - 1, x] = True
            q.append((y - 1, x))
        if y + 1 < h and not bg[y + 1, x] and is_bg_cand[y + 1, x]:
            bg[y + 1, x] = True
            q.append((y + 1, x))
        if x > 0 and not bg[y, x - 1] and is_bg_cand[y, x - 1]:
            bg[y, x - 1] = True
            q.append((y, x - 1))
        if x + 1 < w and not bg[y, x + 1] and is_bg_cand[y, x + 1]:
            bg[y, x + 1] = True
            q.append((y, x + 1))

    return bg, dist


def clean_enclosed_hair_white_pockets(rgb, bg, head_box_uv, face_ellipse_uv):
    h, w, _ = rgb.shape
    u0, v0, u1, v1 = head_box_uv
    x0, y0, x1, y1 = int(u0 * w), int(v0 * h), int(u1 * w), int(v1 * h)
    fu, fv, frx, fry, aspect = face_ellipse_uv

    dist = np.max(255.0 - rgb, axis=2)
    sat = np.max(rgb, axis=2) - np.min(rgb, axis=2)
    cand = (~bg) & (dist < 28.0) & (sat < 14.0)

    yy, xx = np.indices((h, w))
    u = xx / float(w)
    v = yy / float(h)
    in_face = (((u - fu) * aspect / (frx * 1.15)) ** 2 + ((v - fv) / (fry * 1.15)) ** 2) < 1.0
    cand &= (~in_face)

    sub = cand[y0:y1, x0:x1]
    sh, sw = sub.shape
    vis = np.zeros_like(sub)
    removed = 0
    for r in range(sh):
        for c in range(sw):
            if sub[r, c] and not vis[r, c]:
                comp = []
                q = deque([(r, c)])
                vis[r, c] = True
                while q:
                    cy, cx = q.popleft()
                    comp.append((cy, cx))
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < sh and 0 <= nx < sw and sub[ny, nx] and not vis[ny, nx]:
                            vis[ny, nx] = True
                            q.append((ny, nx))
                if 6 <= len(comp) <= 2500:
                    for cy, cx in comp:
                        bg[y0 + cy, x0 + cx] = True
                    removed += 1
    return bg, removed


def bleed_rgb_into_transparent(rgba, passes=5, solid_thresh=215):
    h, w, _ = rgba.shape
    out_rgb = rgba[..., :3].astype(np.float32)
    filled = rgba[..., 3] > solid_thresh
    for _ in range(passes):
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
    res = rgba.copy()
    res[..., :3] = np.clip(out_rgb, 0, 255).astype(np.uint8)
    return res


def make_clean_rgba(rgb, bg, dist):
    h, w, _ = rgb.shape
    fg = (~bg).astype(np.float32)
    bg_img = Image.fromarray((bg.astype(np.uint8) * 255))
    bg_dil1 = np.array(bg_img.filter(ImageFilter.MaxFilter(3))) > 0
    bg_dil2 = np.array(bg_img.filter(ImageFilter.MaxFilter(5))) > 0
    edge_band = (~bg) & bg_dil2

    alpha = fg.copy()
    soft_a = np.clip((dist - 16.0) / 72.0, 0.0, 1.0)
    is_light_edge = edge_band & (dist < 110.0)
    alpha[is_light_edge] = np.minimum(alpha[is_light_edge], soft_a[is_light_edge])
    outer1 = (~bg) & bg_dil1
    alpha[outer1] = np.minimum(alpha[outer1], np.clip((dist[outer1] - 14.0) / 54.0, 0.0, 0.92))

    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return bleed_rgb_into_transparent(rgba, passes=5, solid_thresh=216)


def harmonic_inpaint(rgb_arr, mask, known, init_passes=45, smooth_passes=35):
    if not np.any(mask):
        return rgb_arr
    h, w, _ = rgb_arr.shape
    work = rgb_arr.copy().astype(np.float32)
    filled = known.copy()
    for _ in range(init_passes):
        need = mask & (~filled) & (
            np.roll(filled, 1, 0) | np.roll(filled, -1, 0) |
            np.roll(filled, 1, 1) | np.roll(filled, -1, 1)
        )
        if not np.any(need):
            break
        acc = np.zeros_like(work)
        cnt = np.zeros((h, w, 1), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            sf = np.roll(np.roll(filled, dy, 0), dx, 1)
            sc = np.roll(np.roll(work, dy, 0), dx, 1)
            m = (need & sf)[..., None]
            acc += np.where(m, sc, 0.0)
            cnt += m.astype(np.float32)
        upd = need & (cnt[..., 0] > 0)
        work[upd] = acc[upd] / cnt[upd]
        filled[upd] = True
    for _ in range(smooth_passes):
        avg = (
            np.roll(work, 1, 0) + np.roll(work, -1, 0) +
            np.roll(work, 1, 1) + np.roll(work, -1, 1)
        ) * 0.25
        work[mask] = avg[mask]
    return work


# ---------------------------------------------------------------------------
# 3. Map 1K ROI Back into Target Canvas & Extract Head/Body via AI Dual-Image Diff
# ---------------------------------------------------------------------------
def map_roi_to_target(roi_arr_1024: np.ndarray, roi_info: dict, target_w: int, target_h: int):
    """Map a 1024x1024 ROI array (RGB or RGBA) accurately into target (target_w, target_h) canvas coordinates."""
    sx = target_w / float(roi_info["src_w"])
    sy = target_h / float(roi_info["src_h"])
    tx0 = int(round(roi_info["x0"] * sx))
    ty0 = int(round(roi_info["y0"] * sy))
    tx1 = int(round((roi_info["x0"] + roi_info["size"]) * sx))
    ty1 = int(round((roi_info["y0"] + roi_info["size"]) * sy))
    tw, th = tx1 - tx0, ty1 - ty0
    pil = Image.fromarray(np.clip(roi_arr_1024, 0, 255).astype(np.uint8))
    resized = np.asarray(pil.resize((tw, th), Image.Resampling.LANCZOS))
    return resized, (tx0, ty0, tx1, ty1)


def extract_head_body_ai_diff(
    pose_name: str,
    full_rgba: np.ndarray,
    full_rgb: np.ndarray,
    roi_info: dict,
    ref_1k: np.ndarray,
    headless_raw_img: Image.Image,
    cfg: dict,
):
    """True touchme.md Dual-Image AI-Diff Head & Body Separation at 1024x1024 resolution!
    - Zero missing cheek outline, zero thick jagged chin, zero V-neck shadow, zero white seam, zero grey arm block!
    """
    h, w, _ = full_rgba.shape
    yy1k, xx1k = np.indices((ROI_SIZE, ROI_SIZE))
    u1k = xx1k / float(ROI_SIZE)
    v1k = yy1k / float(ROI_SIZE)

    # 1. Anchor mask in 1024x1024 ROI strictly OUTSIDE head/hair/neck edit region (locks on chest/lace/arms/shoulders!)
    non_white = np.max(255.0 - ref_1k, axis=2) > 20.0
    anchor = non_white.copy()
    hx0, hy0, hx1, hy1 = cfg["anchor_exclude_roi"]
    anchor[int(hy0 * ROI_SIZE):int(hy1 * ROI_SIZE), int(hx0 * ROI_SIZE):int(hx1 * ROI_SIZE)] = False

    hl_1k, align_meta = align_roi_to_ref(ref_1k, headless_raw_img, anchor)
    # Match subtle global skin/exposure drift strictly on untouched body skin pixels in anchor
    rb_ref = ref_1k[..., 0] - ref_1k[..., 2]
    luma_ref = 0.299 * ref_1k[..., 0] + 0.587 * ref_1k[..., 1] + 0.114 * ref_1k[..., 2]
    skin_anchor = anchor & (rb_ref > 16.0) & (luma_ref > 110.0)
    hl_1k = color_match_local(hl_1k, ref_1k, skin_anchor, max_delta=12.0)
    print(f"[{pose_name}] headless align:", align_meta)

    # Save 1K alignment check image into purple_v2_work for QA
    Image.fromarray(np.clip(hl_1k, 0, 255).astype(np.uint8)).save(WORK_DIR / f"{pose_name}_hl_aligned.png")

    # 2. Clean exterior white bg of aligned headless 1K image + original ref 1K image
    hl_bg_1k, hl_dist_1k = flood_bg_mask(hl_1k, thresh=20.0, shadow_luma=238.0, shadow_sat=12.0)
    ref_bg_1k, ref_dist_1k = flood_bg_mask(ref_1k, thresh=18.0, shadow_luma=240.0, shadow_sat=12.0)
    hl_rgba_1k = make_clean_rgba(hl_1k, hl_bg_1k, hl_dist_1k)
    ref_fg_1k = ~ref_bg_1k

    # 3. Dual-image diff at 1024x1024!
    diff_1k = np.max(np.abs(ref_1k - hl_1k), axis=2)
    hl_fg_1k = ~hl_bg_1k

    # 3a) Extract EXACT face interior + untouched original jawline/cheek dark ink contour!
    #     Flood-fill bright face skin from face center, stopping cleanly at dark jawline ink OR hair!
    #     This keeps 100.0% of the artist's original thin jawline & cheek black line while
    #     EXCLUDING the V-shaped neck cast shadow right below the chin!
    f_cx, f_cy = int(round(cfg["face_seed_roi"][0] * ROI_SIZE)), int(round(cfg["face_seed_roi"][1] * ROI_SIZE))
    # Inside the face oval, skin is bright warm (luma > 138) or lips/eyes/nose-shadow inside the face box
    fx0, fy0, fx1, fy1 = [int(round(t * ROI_SIZE)) for t in cfg["face_box_roi"]]
    in_fbox = (xx1k >= fx0) & (xx1k <= fx1) & (yy1k >= fy0) & (yy1k <= fy1)

    # Jawline barrier: crisp dark ink pixels along the lower/side border of the face (luma < 125)
    # Only apply barrier strictly in the lower/outer jaw zone (below eyes!) so eyes/brows don't block the flood!
    y_below_eyes = int(round(cfg["eye_y_roi"] * ROI_SIZE))
    is_jaw_ink = (yy1k >= y_below_eyes) & (luma_ref < 130.0) & in_fbox
    # Also stop if we cross into purple hair (cool color: b > r - 4 & luma < 165)
    is_cool_hair = ((ref_1k[..., 2] - ref_1k[..., 0]) > -2.0) & (luma_ref < 165.0)
    # Face interior walkable pixels: inside face box, not jaw ink, not cool hair, not exterior white bg
    face_walk = in_fbox & ref_fg_1k & (~is_jaw_ink) & (~is_cool_hair)
    face_int = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
    q = deque()
    for dy in range(-12, 13):
        for dx in range(-12, 13):
            ny, nx = f_cy + dy, f_cx + dx
            if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and face_walk[ny, nx] and not face_int[ny, nx]:
                face_int[ny, nx] = True
                q.append((ny, nx))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and face_walk[ny, nx] and not face_int[ny, nx]:
                face_int[ny, nx] = True
                q.append((ny, nx))

    # Fill any tiny interior holes inside face_int (eyes/brows/mouth/nostrils)
    ext_f = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
    q2 = deque([(0, 0)])
    ext_f[0, 0] = True
    while q2:
        cy, cx = q2.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and (not ext_f[ny, nx]) and (not face_int[ny, nx]):
                ext_f[ny, nx] = True
                q2.append((ny, nx))
    face_solid = (~ext_f) & in_fbox

    # NOW capture the EXACT original dark jawline & cheek outline hugging face_solid!
    # Dilate face_solid by 5px at 1K (= ~2.5px at target) and grab dark jawline ink pixels right on the border!
    face_dil_ink = np.array(Image.fromarray((face_solid.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(11))) > 0
    jaw_outline_px = face_dil_ink & (~face_solid) & in_fbox & ref_fg_1k & (luma_ref < 165.0)
    # Also grab 1px AA pixels hugging jaw_outline_px on the outer rim (only if cool/dark or high-diff, NEVER peach V-shadow!)
    face_with_jaw = face_solid | jaw_outline_px

    # Optional ear include box (for ears sitting slightly outside face flood)
    if "ear_boxes_roi" in cfg:
        for ex0, ey0, ex1, ey1 in cfg["ear_boxes_roi"]:
            in_ear = (u1k >= ex0) & (u1k <= ex1) & (v1k >= ey0) & (v1k <= ey1)
            # Only include pixels that are head (diff > 22 or hl_bg_1k) inside ear box!
            face_with_jaw |= (in_ear & ref_fg_1k & (hl_bg_1k | (diff_1k > 22.0)))

    # 3b) Hair + Silver Earrings mask via Dual-Image Diff!
    #     - Over empty white headless background: 100% of ref_fg_1k inside head_box_roi!
    #     - Over headless body (neck, shoulders, lace, raised arm): diff_1k > 22 AND NOT warm bare skin!
    #       (Warm bare skin on the neck/shoulder/arm has rb > 18 & luma > 105; purple hair has rb < 8; silver earrings |rb| < 16!)
    hbx0, hby0, hbx1, hby1 = cfg["head_box_roi"]
    in_hbox = (u1k >= hbx0) & (u1k <= hbx1) & (v1k >= hby0) & (v1k <= hby1)
    is_warm_body_skin = (rb_ref > 18.0) & (luma_ref > 105.0)

    # Protect silver tassel earrings (neutral grey/white)
    near_earrings = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
    for eu, ev in cfg.get("earring_centers_roi", []):
        near_earrings |= (((u1k - eu) / 0.045) ** 2 + ((v1k - ev) / 0.105) ** 2) <= 1.0

    # Hair/earring pixels over empty headless background (100% exact!)
    head_over_bg = in_hbox & ref_fg_1k & hl_bg_1k
    # Hair/earring pixels overlapping headless body (strictly diff > 22, cool hair or silver earring!)
    # Exclude resting fingers on p5 where diff < 28 or warm skin!
    hair_over_body = in_hbox & ref_fg_1k & hl_fg_1k & (diff_1k > 22.0) & (
        (~is_warm_body_skin) | near_earrings
    )
    # Exclude any tiny warm-gold lace sparkle on headless body that isn't cool purple or earring
    is_purple_or_dark = ((rb_ref < 8.0) & (luma_ref < 180.0)) | near_earrings
    hair_over_body &= is_purple_or_dark

    head_cand_1k = face_with_jaw | head_over_bg | hair_over_body
    # Strictly exclude resting fingers box on p5 (fingers exist identically in headless!)
    hand_fg_rgba = None
    hand_mask_1k = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
    if "hand_box_roi" in cfg:
        fxh0, fyh0, fxh1, fyh1 = cfg["hand_box_roi"]
        in_hand_box = (u1k >= fxh0) & (u1k <= fxh1) & (v1k >= fyh0) & (v1k <= fyh1)
        # In p5_upper_headless, her resting hand & fingers sit CLEANLY on pure white background!
        hand_mask_1k = in_hand_box & hl_fg_1k
        # Exclude fingers from head_cand_1k (with 1px guard)
        head_cand_1k &= (~hand_mask_1k)

    # Keep single main connected component seeded from face center (drops any stray isolated specs!)
    # Small 3x3 morphological closing first to bridge any 1px specular line inside earrings/hair
    hc_closed = np.array(
        Image.fromarray((head_cand_1k.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    ) > 127
    hc_closed &= ref_fg_1k & in_hbox & (~hand_mask_1k)

    head_mask_1k = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
    q3 = deque([(f_cy, f_cx)])
    head_mask_1k[f_cy, f_cx] = True
    while q3:
        cy, cx = q3.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and hc_closed[ny, nx] and not head_mask_1k[ny, nx]:
                head_mask_1k[ny, nx] = True
                q3.append((ny, nx))

    # Clean ANY enclosed pure-white background pockets trapped between hair strands & raised arm/shoulders
    # (strictly outside face_solid so eye whites/teeth/earrings are 100% protected!)
    dist_1k = np.max(255.0 - ref_1k, axis=2)
    sat_1k = np.max(ref_1k, axis=2) - np.min(ref_1k, axis=2)
    # Exclude face & silver earrings from white-pocket removal
    white_pocket_cand = head_mask_1k & (~face_solid) & (~near_earrings) & (dist_1k < 34.0) & (sat_1k < 18.0)
    if np.any(white_pocket_cand):
        # Remove connected pure-white background pockets (area >= 12 px at 1K)
        wp_vis = np.zeros_like(white_pocket_cand)
        ys_wp, xs_wp = np.where(white_pocket_cand)
        for ry, rx in zip(ys_wp, xs_wp):
            if not wp_vis[ry, rx]:
                comp = []
                qwp = deque([(ry, rx)])
                wp_vis[ry, rx] = True
                while qwp:
                    cy, cx = qwp.popleft()
                    comp.append((cy, cx))
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and white_pocket_cand[ny, nx] and not wp_vis[ny, nx]:
                            wp_vis[ny, nx] = True
                            qwp.append((ny, nx))
                if len(comp) >= 12:
                    for cy, cx in comp:
                        head_mask_1k[cy, cx] = False
                        ref_bg_1k[cy, cx] = True

    # Build crisp 1K head RGBA with smooth 1.2px AA ONLY on internal body-overlap cuts (preserving untouched exterior AA!)
    hm_u8 = (head_mask_1k.astype(np.uint8) * 255)
    hm_soft = np.array(Image.fromarray(hm_u8).filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    hm_er = np.array(Image.fromarray(hm_u8).filter(ImageFilter.MinFilter(3))) > 127

    # Exterior alpha from ref_1k (clean anti-aliased against white bg)
    ref_clean_1k = make_clean_rgba(ref_1k, ref_bg_1k, ref_dist_1k)
    ref_a_1k = ref_clean_1k[..., 3].astype(np.float32) / 255.0

    head_a_1k = np.where(hm_er, ref_a_1k, np.minimum(ref_a_1k, hm_soft))
    # Where head is strictly over empty white headless bg, keep full untouched ref_a_1k inside head_mask_1k!
    head_a_1k = np.where(head_mask_1k & hl_bg_1k, ref_a_1k, head_a_1k)
    head_a_1k = np.where(head_a_1k < 0.06, 0.0, head_a_1k)

    head_rgba_1k = np.zeros((ROI_SIZE, ROI_SIZE, 4), dtype=np.uint8)
    head_rgba_1k[..., :3] = ref_clean_1k[..., :3]
    head_rgba_1k[..., 3] = np.clip(head_a_1k * 255.0, 0, 255).astype(np.uint8)

    # For p5 (purple_floor): seamlessly fill the tiny purple hair tip behind her 3 resting fingertips
    # STRICTLY inside the true curved outer hair silhouette, AND extract crystal-clean foreground hand from hl_rgba_1k!
    if "hand_box_roi" in cfg:
        hcv = np.array(cfg["hair_behind_fingers_v"], dtype=np.float32)
        hcu = np.array(cfg["hair_behind_fingers_u"], dtype=np.float32)
        u_lim = np.interp(v1k, hcv, hcu)
        # Fill the tiny purple hair tip behind her 3 resting fingertips strictly inside the true outer hair curve
        f_ov = hand_mask_1k & (~head_mask_1k) & (u1k >= 0.45) & (u1k <= u_lim) & (v1k >= hcv[0]) & (v1k <= hcv[-1])
        if np.any(f_ov):
            h_known = head_mask_1k & (~face_with_jaw) & (rb_ref < 6.0) & (luma_ref < 145.0)
            inp_h = harmonic_inpaint(head_rgba_1k[..., :3].astype(np.float32), f_ov, h_known, 35, 30)
            edge_aa = np.clip((u_lim - u1k) * ROI_SIZE / 3.0, 0.0, 1.0)
            head_rgba_1k[..., :3] = np.where(f_ov[..., None], np.clip(inp_h, 0, 255).astype(np.uint8), head_rgba_1k[..., :3])
            head_rgba_1k[..., 3] = np.where(f_ov, np.maximum(head_rgba_1k[..., 3], np.clip(edge_aa * 255.0, 0, 255).astype(np.uint8)), head_rgba_1k[..., 3])

        # Foreground hand layer straight from hl_rgba_1k (where fingers sit cleanly on pure white bg!)
        fxh0, fyh0, fxh1, fyh1 = cfg["hand_box_roi"]
        hand_feather = smoothstep_np(fxh1, fxh1 - 0.06, u1k) * smoothstep_np(fyh1, fyh1 - 0.05, v1k)
        hand_1k_rgba = np.zeros((ROI_SIZE, ROI_SIZE, 4), dtype=np.uint8)
        hand_1k_rgba[..., :3] = hl_rgba_1k[..., :3]
        hand_1k_rgba[..., 3] = np.clip(
            hl_rgba_1k[..., 3].astype(np.float32) * hand_mask_1k.astype(np.float32) * hand_feather,
            0, 255
        ).astype(np.uint8)
        hand_1k_rgba = bleed_rgb_into_transparent(hand_1k_rgba, passes=5)
        hand_sub, (tx0, ty0, tx1, ty1) = map_roi_to_target(hand_1k_rgba, roi_info, w, h)
        hand_fg_rgba = np.zeros_like(full_rgba)
        hand_fg_rgba[ty0:ty1, tx0:tx1] = hand_sub

    head_rgba_1k = bleed_rgb_into_transparent(head_rgba_1k, passes=5)

    # 4. Map 1K head & headless body back into full target canvas (900x1200 or 756x1344) with LANCZOS!
    head_sub, (tx0, ty0, tx1, ty1) = map_roi_to_target(head_rgba_1k, roi_info, w, h)
    head_rgba = np.zeros_like(full_rgba)
    head_rgba[ty0:ty1, tx0:tx1] = head_sub

    hl_sub, _ = map_roi_to_target(hl_rgba_1k, roi_info, w, h)
    # Feather the headless ROI smoothly into untouched full_rgba strictly around the inner ROI border (18px feather)
    # so below chest/arm/sofa is 100% untouched original full_rgba, and above/around head+neck+shoulders is 100% clean AI headless!
    bh, bw = ty1 - ty0, tx1 - tx0
    byy, bxx = np.indices((bh, bw))
    # Smooth border blend on bottom, left, right edges (top of ROI is pure white air anyway!)
    m_bot = smoothstep_np(bh - 2.0, bh - 28.0, byy.astype(np.float32))
    m_left = smoothstep_np(2.0, 24.0, bxx.astype(np.float32))
    m_right = smoothstep_np(bw - 2.0, bw - 24.0, bxx.astype(np.float32))
    # Keep left edge 1.0 if ROI touches/near image left border
    if tx0 < 35:
        m_left[:] = 1.0
    if tx1 > w - 35:
        m_right[:] = 1.0
    blend_w = (m_bot * m_left * m_right)[..., None]

    body_rgba = full_rgba.copy().astype(np.float32)
    orig_patch = body_rgba[ty0:ty1, tx0:tx1]
    hl_f = hl_sub.astype(np.float32)
    # Alpha-weighted blend so RGB never mixes with transparent background RGB
    new_a = orig_patch[..., 3:4] * (1.0 - blend_w) + hl_f[..., 3:4] * blend_w
    w_o = orig_patch[..., 3:4] * (1.0 - blend_w)
    w_h = hl_f[..., 3:4] * blend_w
    new_rgb = np.where(
        (w_o + w_h) > 1.0,
        (orig_patch[..., :3] * w_o + hl_f[..., :3] * w_h) / np.maximum(1.0, w_o + w_h),
        hl_f[..., :3]
    )
    body_rgba[ty0:ty1, tx0:tx1, :3] = new_rgb
    body_rgba[ty0:ty1, tx0:tx1, 3:4] = new_a
    body_rgba = bleed_rgb_into_transparent(np.clip(body_rgba, 0, 255).astype(np.uint8), passes=5)

    # Compute tight head UV bounds
    ys_h, xs_h = np.where(head_rgba[..., 3] > 10)
    pad_x, pad_y = int(0.025 * w), int(0.020 * h)
    hx0_t = max(0, int(xs_h.min()) - pad_x)
    hy0_t = max(0, int(ys_h.min()) - pad_y)
    hx1_t = min(w - 1, int(xs_h.max()) + pad_x)
    hy1_t = min(h - 1, int(ys_h.max()) + pad_y)
    head_uv_bounds = [round(hx0_t / w, 4), round(hy0_t / h, 4), round(hx1_t / w, 4), round(hy1_t / h, 4)]

    return body_rgba, head_rgba, head_uv_bounds, hand_fg_rgba


# ---------------------------------------------------------------------------
# 4. 1K Dual-Image Diff Native Open-Mouth Patch Extractor
# ---------------------------------------------------------------------------
def extract_mouth_ai_diff(
    pose_name: str,
    head_rgba: np.ndarray,
    roi_info: dict,
    ref_1k: np.ndarray,
    mouth_raw_img: Image.Image,
    cfg: dict,
):
    """Extract a 100% native Korean manhwa open-mouth patch via 1K subpixel alignment + local diff!
    Strictly stays well above the chin dark outline -> ZERO fake teeth, ZERO chin artifact, ZERO oval halo!"""
    h, w, _ = head_rgba.shape
    yy1k, xx1k = np.indices((ROI_SIZE, ROI_SIZE))
    u1k = xx1k / float(ROI_SIZE)
    v1k = yy1k / float(ROI_SIZE)

    mx0, my0, mx1, my1 = cfg["mouth_box_roi"]
    in_mbox = (u1k >= mx0) & (u1k <= mx1) & (v1k >= my0) & (v1k <= my1)

    non_white = np.max(255.0 - ref_1k, axis=2) > 20.0
    anchor = non_white & (~in_mbox)
    aligned_m, align_meta = align_roi_to_ref(ref_1k, mouth_raw_img, anchor)

    # Local skin color match strictly on the pure skin ring around the mouth box!
    rb_ref = ref_1k[..., 0] - ref_1k[..., 2]
    luma_ref = 0.299 * ref_1k[..., 0] + 0.587 * ref_1k[..., 1] + 0.114 * ref_1k[..., 2]
    ring = (
        (u1k >= mx0 - 0.10) & (u1k <= mx1 + 0.10) &
        (v1k >= my0 - 0.08) & (v1k <= my1 + 0.06) &
        (~in_mbox) & (rb_ref > 15.0) & (luma_ref > 160.0)
    )
    aligned_m = color_match_local(aligned_m, ref_1k, ring, max_delta=14.0)
    print(f"[{pose_name}] mouth align:", align_meta)

    Image.fromarray(np.clip(aligned_m, 0, 255).astype(np.uint8)).save(WORK_DIR / f"{pose_name}_mouth_aligned.png")

    # Pixel diff strictly inside upright mouth ellipse (drops any detached jawline/chin corner specks!)
    diff_m = np.max(np.abs(aligned_m - ref_1k), axis=2)
    chin_v_lim = cfg["chin_guard_v_roi"]
    mcx_r = 0.5 * (mx0 + mx1)
    mcy_r = 0.5 * (my0 + my1)
    mrx_r = 0.48 * (mx1 - mx0)
    mry_r = 0.46 * (my1 - my0)
    in_mouth_ell = (((u1k - mcx_r) / mrx_r) ** 2 + ((v1k - mcy_r) / mry_r) ** 2) <= 1.0
    core_raw = in_mbox & in_mouth_ell & (diff_m > 13.0) & (v1k <= chin_v_lim - 0.025)

    # Keep ONLY the single largest connected component (the actual mouth!) -> ZERO stray corner specks!
    core = np.zeros_like(core_raw)
    cvis = np.zeros_like(core_raw)
    best_cc = []
    ys_cr, xs_cr = np.where(core_raw)
    for ry, rx in zip(ys_cr, xs_cr):
        if not cvis[ry, rx]:
            comp = []
            qc = deque([(ry, rx)])
            cvis[ry, rx] = True
            while qc:
                cy, cx = qc.popleft()
                comp.append((cy, cx))
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and core_raw[ny, nx] and not cvis[ny, nx]:
                        cvis[ny, nx] = True
                        qc.append((ny, nx))
            if len(comp) > len(best_cc):
                best_cc = comp
    for cy, cx in best_cc:
        core[cy, cx] = True

    mask_u8 = (core.astype(np.uint8) * 255)
    # Generous opaque pure-skin collar (~15px at target) so outer-rim-locked mesh deformation
    # keeps 100% of lips inside innerW=1.0 while outer skin border locks 1:1 over original closed lips!
    m_pil = Image.fromarray(mask_u8).filter(ImageFilter.MaxFilter(39)).filter(ImageFilter.GaussianBlur(11.0))
    alpha_1k = np.clip(np.asarray(m_pil, dtype=np.float32) / 255.0 * 1.60, 0.0, 1.0)
    # Soft elliptical guard + strict chin guard (stays strictly above chin outline!)
    ell_r = np.sqrt(((u1k - mcx_r) / (mrx_r * 1.24)) ** 2 + ((v1k - mcy_r) / (mry_r * 1.24)) ** 2)
    box_guard = smoothstep_np(1.24, 0.92, ell_r) * smoothstep_np(chin_v_lim, chin_v_lim - 0.040, v1k)
    alpha_1k *= box_guard
    alpha_1k = np.where(alpha_1k < 0.02, 0.0, alpha_1k)

    mouth_rgba_1k = np.zeros((ROI_SIZE, ROI_SIZE, 4), dtype=np.uint8)
    mouth_rgba_1k[..., :3] = np.clip(aligned_m, 0, 255).astype(np.uint8)
    mouth_rgba_1k[..., 3] = np.clip(alpha_1k * 255.0, 0, 255).astype(np.uint8)
    mouth_rgba_1k = bleed_rgb_into_transparent(mouth_rgba_1k, passes=5, solid_thresh=160)

    # Map to full target canvas
    m_sub, (tx0, ty0, tx1, ty1) = map_roi_to_target(mouth_rgba_1k, roi_info, w, h)
    patch_arr = np.zeros_like(head_rgba)
    patch_arr[ty0:ty1, tx0:tx1] = m_sub
    patch_arr[..., 3] = np.minimum(patch_arr[..., 3], head_rgba[..., 3])
    patch_arr = bleed_rgb_into_transparent(patch_arr, passes=4, solid_thresh=160)

    ys, xs = np.where(patch_arr[..., 3] > 8)
    pad = 10
    uv_bounds = [
        round(max(0, int(xs.min()) - pad) / w, 4),
        round(max(0, int(ys.min()) - pad) / h, 4),
        round(min(w - 1, int(xs.max()) + pad) / w, 4),
        round(min(h - 1, int(ys.max()) + pad) / h, 4),
    ]

    # Measure exact mouth center & upright outer-rim radii in normalized aspect-corrected coords
    yc, xc = np.where(core)
    cx_t = tx0 + float(np.mean(xc)) / ROI_SIZE * (tx1 - tx0)
    cy_t = ty0 + float(np.mean(yc)) / ROI_SIZE * (ty1 - ty0)
    exact_mouth_uv = [round(cx_t / w, 5), round(cy_t / h, 5)]
    tilt = cfg["head_tilt_rad"]
    cT, sT = math.cos(tilt), math.sin(tilt)
    dx_c = (xc - np.mean(xc)) / ROI_SIZE * (tx1 - tx0)
    dy_c = (yc - np.mean(yc)) / ROI_SIZE * (ty1 - ty0)
    ly_c = -dx_c * sT + dy_c * cT
    lip_top_px = float(np.percentile(ly_c, 12))
    mouth_lip_top_dy = round(lip_top_px / float(h), 5)

    # Measure exact opaque patch outer skin rim radii (in upright aspect-corrected normalized units)
    yp, xp = np.where(patch_arr[..., 3] > 180)
    aspect = float(w) / float(h)
    pdx = (xp / float(w) - exact_mouth_uv[0]) * aspect
    pdy = yp / float(h) - exact_mouth_uv[1]
    plx = pdx * cT + pdy * sT
    ply = -pdx * sT + pdy * cT
    mouth_rim_rx = round(float(np.percentile(np.abs(plx), 97)), 5)
    mouth_rim_ry = round(float(np.percentile(np.abs(ply), 97)), 5)

    return patch_arr, uv_bounds, exact_mouth_uv, mouth_lip_top_dy, mouth_rim_rx, mouth_rim_ry


# ---------------------------------------------------------------------------
# 5. 1K Dual-Image Diff Sofa Barefoot Feet Split (ZERO chewed instep edges!)
# ---------------------------------------------------------------------------
def split_sofa_feet_ai_diff(full_rgba: np.ndarray, roi_info: dict, ref_1k: np.ndarray, clean_sofa_img: Image.Image):
    """Extract silky-smooth barefoot black-stockinged lower calves & feet on purple_sofa via 1K AI clean-sofa diff!
    Preserves 100.0% of the untouched original black outer ink outline on instep & toes (ZERO luma-threshold jagged dots!)."""
    h, w, _ = full_rgba.shape
    yy1k, xx1k = np.indices((ROI_SIZE, ROI_SIZE))
    u1k = xx1k / float(ROI_SIZE)
    v1k = yy1k / float(ROI_SIZE)

    # Anchor on purple dress fold (left-bottom) + right/bottom cream sofa cushions (outside the legs/feet)
    # Legs occupy diagonal band from upper-left (0.0..0.4, 0.0..0.3) down-right to (0.35..0.95, 0.45..0.82)
    diag_dist = np.abs((v1k - 0.12) - 0.85 * (u1k - 0.15))
    in_leg_band = (diag_dist < 0.28) & (u1k > 0.02) & (u1k < 0.96) & (v1k < 0.86)
    anchor = ~in_leg_band

    sofa_1k, align_meta = align_roi_to_ref(ref_1k, clean_sofa_img, anchor)
    # Color-match cream sofa cushions around the feet
    luma_ref = 0.299 * ref_1k[..., 0] + 0.587 * ref_1k[..., 1] + 0.114 * ref_1k[..., 2]
    sofa_ring = anchor & (luma_ref > 175.0) & (u1k > 0.35)
    sofa_1k = color_match_local(sofa_1k, ref_1k, sofa_ring, max_delta=12.0)
    print("[purple_sofa] clean sofa align:", align_meta)

    Image.fromarray(np.clip(sofa_1k, 0, 255).astype(np.uint8)).save(WORK_DIR / "purple_sofa_clean_sofa_aligned.png")

    # Compute diff against clean cream sofa!
    # Exclude purple dress on far left (b - r > 12 & u < 0.32 & v > 0.35)
    is_purple_dress = ((ref_1k[..., 2] - ref_1k[..., 0]) > 8.0) & (u1k < 0.36) & (v1k > 0.32)
    diff_1k = np.max(np.abs(ref_1k - sofa_1k), axis=2)

    # Cut line across mid-shin (in target UV: cut_v = 0.590 - 0.58 * (u - 0.690))
    # Map 1K coords to target UV:
    sx = w / float(roi_info["src_w"])
    sy = h / float(roi_info["src_h"])
    u_tgt = (roi_info["x0"] + u1k * roi_info["size"]) * sx / float(w)
    v_tgt = (roi_info["y0"] + v1k * roi_info["size"]) * sy / float(h)
    cut_v = 0.590 - 0.58 * (u_tgt - 0.690)
    seam_dist_px = (v_tgt - cut_v) * h  # in target 1200px units

    # Core black-stockinged feet & lower calves: luma < 126 cleanly captures the ENTIRE closed dark outer ink outline
    # & stocking body while 100% rejecting the exterior beige sofa cast shadow (luma > 130);
    # then exterior flood-fill `~ext_ft` below automatically fills 100% of enclosed shiny stocking highlights!
    leg_cand = (~is_purple_dress) & (seam_dist_px >= -4.0) & (u_tgt >= 0.69) & (v_tgt <= 0.755) & (luma_ref < 126.0) & (diff_1k > 24.0)
    seeds_tgt = [(0.755, 0.640), (0.815, 0.690), (0.855, 0.630), (0.915, 0.680)]
    foot_cc = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
    q = deque()
    for su, sv in seeds_tgt:
        rx = int(round(((su * w) / sx - roi_info["x0"]) / roi_info["size"] * ROI_SIZE))
        ry = int(round(((sv * h) / sy - roi_info["y0"]) / roi_info["size"] * ROI_SIZE))
        for dy in range(-18, 19):
            for dx in range(-18, 19):
                ny, nx = ry + dy, rx + dx
                if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and leg_cand[ny, nx] and not foot_cc[ny, nx]:
                    foot_cc[ny, nx] = True
                    q.append((ny, nx))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and leg_cand[ny, nx] and not foot_cc[ny, nx]:
                foot_cc[ny, nx] = True
                q.append((ny, nx))

    # Flood-fill exterior of foot_cc to close ANY interior stocking highlight pinholes 100% solidly!
    ext_ft = np.zeros((ROI_SIZE, ROI_SIZE), dtype=bool)
    q_ext = deque([(ROI_SIZE - 1, ROI_SIZE - 1), (0, ROI_SIZE - 1), (ROI_SIZE - 1, 0)])
    for sy_e, sx_e in list(q_ext):
        if not foot_cc[sy_e, sx_e]:
            ext_ft[sy_e, sx_e] = True
    while q_ext:
        cy, cx = q_ext.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and (not ext_ft[ny, nx]) and (not foot_cc[ny, nx]):
                ext_ft[ny, nx] = True
                q_ext.append((ny, nx))
    foot_solid = ~ext_ft

    # Smooth 3x3 closing + crisp 2px outer AA collar ONLY on dark/ink pixels (luma < 175 -> NEVER grabs cream shadow!)
    foot_closed = np.array(
        Image.fromarray((foot_solid.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    ) > 127
    foot_dil = np.array(Image.fromarray((foot_closed.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(5))) > 127
    rim_a = np.where(foot_dil & (luma_ref < 178.0), smoothstep_np(16.0, 58.0, diff_1k) * smoothstep_np(180.0, 132.0, luma_ref), 0.0)
    fg_a_1k = np.where(foot_closed, 1.0, rim_a)
    fg_a_blur = np.array(Image.fromarray(np.clip(fg_a_1k * 255, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    foot_er = np.array(Image.fromarray((foot_closed.astype(np.uint8) * 255)).filter(ImageFilter.MinFilter(3))) > 127
    fg_a_1k = np.where(foot_er, 1.0, fg_a_blur)

    # Smooth seam fade across mid-shin cut line
    seam_a = smoothstep_np(-1.0, 12.0, seam_dist_px)
    fg_a_1k *= seam_a
    fg_a_1k = np.where(fg_a_1k < 0.03, 0.0, fg_a_1k)

    feet_rgba_1k = np.zeros((ROI_SIZE, ROI_SIZE, 4), dtype=np.uint8)
    feet_rgba_1k[..., :3] = np.clip(ref_1k, 0, 255).astype(np.uint8)
    feet_rgba_1k[..., 3] = np.clip(fg_a_1k * 255.0, 0, 255).astype(np.uint8)
    feet_rgba_1k = bleed_rgb_into_transparent(feet_rgba_1k, passes=5, solid_thresh=200)

    feet_sub, (tx0, ty0, tx1, ty1) = map_roi_to_target(feet_rgba_1k, roi_info, w, h)
    feet_fg = np.zeros_like(full_rgba)
    feet_fg[ty0:ty1, tx0:tx1] = feet_sub
    feet_fg[..., 3] = np.minimum(feet_fg[..., 3], full_rgba[..., 3])

    # On body_bg: replace ONLY the foot footprint (+16px dilated margin at 1K to swallow cast shadows!) with aligned AI clean sofa!
    # Untouched sofa backrest seam stays 100% original!
    rep_mask_1k = (np.array(Image.fromarray((foot_closed.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(29))) > 127) & (seam_dist_px > 6.0) & (~is_purple_dress)
    rep_soft_1k = np.array(Image.fromarray((rep_mask_1k.astype(np.uint8) * 255)).filter(ImageFilter.GaussianBlur(9.0)), dtype=np.float32) / 255.0
    rep_soft_1k *= smoothstep_np(5.0, 14.0, seam_dist_px)
    rep_soft_1k[is_purple_dress] = 0.0

    bg_patch_1k = ref_1k * (1.0 - rep_soft_1k[..., None]) + sofa_1k * rep_soft_1k[..., None]
    bg_sub, _ = map_roi_to_target(bg_patch_1k, roi_info, w, h)

    body_bg = full_rgba.copy()
    # Apply only where body is opaque
    body_bg[ty0:ty1, tx0:tx1, :3] = np.where(
        (body_bg[ty0:ty1, tx0:tx1, 3:4] > 0),
        bg_sub,
        body_bg[ty0:ty1, tx0:tx1, :3]
    )
    # Soft right-edge fade so right canvas border never shows a hard cut
    yy, xx = np.indices((h, w))
    right_fade = np.clip((w - 1 - xx) / 10.0, 0.0, 1.0)
    body_bg[..., 3] = np.clip(body_bg[..., 3].astype(np.float32) * right_fade, 0, 255).astype(np.uint8)

    return bleed_rgb_into_transparent(body_bg, passes=4), bleed_rgb_into_transparent(feet_fg, passes=4)


def trace_horizontal_ink_curve(orig_rgb, guide_pts, search_half=8):
    h, w, _ = orig_rgb.shape
    luma = 0.299 * orig_rgb[..., 0] + 0.587 * orig_rgb[..., 1] + 0.114 * orig_rgb[..., 2]
    xs_g = np.array([p[0] for p in guide_pts], dtype=np.float32)
    ys_g = np.array([p[1] for p in guide_pts], dtype=np.float32)

    x_min, x_max = max(0, int(xs_g[0])), min(w - 1, int(xs_g[-1]))
    ys_out = np.zeros(w, dtype=np.float32)
    ys_interp = np.interp(np.arange(x_min, x_max + 1), xs_g, ys_g)
    raw = np.zeros(x_max - x_min + 1, dtype=np.float32)
    for i, x in enumerate(range(x_min, x_max + 1)):
        cy = int(round(ys_interp[i]))
        y0 = max(0, cy - search_half)
        y1 = min(h - 1, cy + search_half)
        seg = luma[y0:y1 + 1, x]
        offsets = np.arange(y0, y1 + 1) - ys_interp[i]
        score = seg + 1.8 * (offsets ** 2)
        raw[i] = y0 + int(np.argmin(score))

    k15 = np.array([1, 2, 3, 4, 5, 6, 7, 8, 7, 6, 5, 4, 3, 2, 1], dtype=np.float32)
    k15 /= k15.sum()
    smooth = np.convolve(np.pad(raw, 7, mode="edge"), k15, mode="valid")
    ys_out[x_min:x_max + 1] = smooth
    ys_out[:x_min] = smooth[0]
    ys_out[x_max + 1:] = smooth[-1]
    return ys_out


# ---------------------------------------------------------------------------
# 6. 1K Dual-Image AI-Diff purple_floor Knee-Down Foreground Leg Split!
#    (ZERO double calf line, ZERO spline notch, ZERO back-leg seam, ZERO grey floor shadow!)
# ---------------------------------------------------------------------------
def split_floor_leg_ai_diff(body_rgba: np.ndarray, roi_info: dict, ref_1k: np.ndarray, clean_back_img: Image.Image):
    """Split purple_floor foreground knee-down leg via 1K AI clean-back-leg diff!"""
    h, w, _ = body_rgba.shape
    yy1k, xx1k = np.indices((ROI_SIZE, ROI_SIZE))
    u1k = xx1k / float(ROI_SIZE)
    v1k = yy1k / float(ROI_SIZE)

    # Anchor strictly on untouched foreground thigh/kneecap + purple dress + upper-right stiletto
    # Exclude the diagonal foreground shin & lower stiletto band!
    s_diag = (u1k - 0.25) * 0.768 + (v1k - 0.22) * 0.640
    p_diag = -(u1k - 0.25) * 0.640 + (v1k - 0.22) * 0.768
    in_fg_shin_zone = (s_diag > 0.14) & (np.abs(p_diag) < 0.22)
    non_white = np.max(255.0 - ref_1k, axis=2) > 20.0
    anchor = non_white & (~in_fg_shin_zone)

    clean_1k, align_meta = align_roi_to_ref(ref_1k, clean_back_img, anchor)
    # Match subtle skin/stocking exposure strictly on untouched foreground thigh & back stiletto
    clean_1k = color_match_local(clean_1k, ref_1k, anchor, max_delta=10.0)
    print("[purple_floor] clean back leg align:", align_meta)
    Image.fromarray(np.clip(clean_1k, 0, 255).astype(np.uint8)).save(WORK_DIR / "purple_floor_clean_back_aligned.png")

    # Clean pure white exterior background on BOTH clean_1k and ref_1k (removes ALL soft grey floor shadows!)
    cb_bg_1k, cb_dist_1k = flood_bg_mask(clean_1k, thresh=20.0, shadow_luma=210.0, shadow_sat=16.0)
    cb_rgba_1k = make_clean_rgba(clean_1k, cb_bg_1k, cb_dist_1k)

    # On ref_1k, flood-fill white background + soft lavender-grey floor shadows cleanly!
    ref_bg_1k, ref_dist_1k = flood_bg_mask(
        ref_1k, thresh=22.0,
        interior_seeds=[(0.62, 0.50), (0.76, 0.62), (0.78, 0.68)],
        shadow_luma=158.0, shadow_sat=26.0
    )
    ref_rgba_1k = make_clean_rgba(ref_1k, ref_bg_1k, ref_dist_1k)
    ref_fg_1k = ~ref_bg_1k
    cb_fg_1k = ~cb_bg_1k

    # 1. Body background layer: seamlessly blend clean_back RGBA into body_rgba inside ROI
    #    (soft 22px border blend on top & left untouched thigh/dress; bottom & right are pure transparent air!)
    cb_sub, (tx0, ty0, tx1, ty1) = map_roi_to_target(cb_rgba_1k, roi_info, w, h)
    bh, bw = ty1 - ty0, tx1 - tx0
    byy, bxx = np.indices((bh, bw))
    m_top = smoothstep_np(2.0, 26.0, byy.astype(np.float32))
    m_left = smoothstep_np(2.0, 24.0, bxx.astype(np.float32))
    blend_w = (m_top * m_left)[..., None]

    body_bg = body_rgba.copy().astype(np.float32)
    orig_p = body_bg[ty0:ty1, tx0:tx1]
    cb_f = cb_sub.astype(np.float32)
    # Note: strictly below purple skirt/back leg, also clean any stray leftover floor shadow right outside tx0!
    new_a = orig_p[..., 3:4] * (1.0 - blend_w) + cb_f[..., 3:4] * blend_w
    w_o = orig_p[..., 3:4] * (1.0 - blend_w)
    w_c = cb_f[..., 3:4] * blend_w
    new_rgb = np.where(
        (w_o + w_c) > 1.0,
        (orig_p[..., :3] * w_o + cb_f[..., :3] * w_c) / np.maximum(1.0, w_o + w_c),
        cb_f[..., :3]
    )
    body_bg[ty0:ty1, tx0:tx1, :3] = new_rgb
    body_bg[ty0:ty1, tx0:tx1, 3:4] = new_a
    # Also clean any stray grey shadow pixel directly below purple skirt on the far-left outside tx0 (x < tx0, y > 955)
    yy_f, xx_f = np.indices((h, w))
    body_bg[(xx_f < tx0 + 6) & (yy_f > 958) & (body_bg[..., 3] > 0) & (
        (np.max(body_bg[..., :3], axis=2) - np.min(body_bg[..., :3], axis=2)) < 26.0
    ) & (body_bg[..., 0] > 110.0), 3] = 0.0
    body_bg_u8 = bleed_rgb_into_transparent(np.clip(body_bg, 0, 255).astype(np.uint8), passes=5)

    # 2. Foreground knee-down leg layer (1024x1024 precision!)
    #    Map exact anatomical knee pivot (322, 848) on 756x1344 into 1K ROI coordinates:
    sx = w / float(roi_info["src_w"])
    sy = h / float(roi_info["src_h"])
    knee_x1k = (322.0 / sx - roi_info["x0"]) / roi_info["size"] * ROI_SIZE
    knee_y1k = (848.0 / sy - roi_info["y0"]) / roi_info["size"] * ROI_SIZE
    ux_s, uy_s = 0.768, 0.640
    # Signed distance along shin from knee center in 1K ROI pixels!
    s_shin_1k = (xx1k - knee_x1k) * ux_s + (yy1k - knee_y1k) * uy_s
    # Perpendicular distance across shin axis in 1K ROI pixels
    p_shin_1k = -(xx1k - knee_x1k) * uy_s + (yy1k - knee_y1k) * ux_s

    # Where clean_back is pure white (past back leg/skirt): 100% EXACT untouched original lower calf + stiletto!
    fg_over_air = ref_fg_1k & cb_bg_1k & (s_shin_1k > 100.0) & (np.abs(p_shin_1k) < 220.0)

    # Where foreground calf crosses OVER back leg & purple skirt & rounded knee stump:
    # Measure exact upper & lower dark ink boundaries of foreground calf at 1K directly from ref_1k!
    # Map verified smooth outer ink guide points from 756x1344 -> 1K ROI coords and trace exact darkest 1K ink!
    def to_1k(pts_tgt):
        return [
            (
                int(round((px / sx - roi_info["x0"]) / roi_info["size"] * ROI_SIZE)),
                int(round((py / sy - roi_info["y0"]) / roi_info["size"] * ROI_SIZE)),
            )
            for px, py in pts_tgt
        ]

    upper_pts_1k = to_1k([
        (338, 800), (362, 822), (384, 836), (400, 845), (420, 857),
        (440, 871), (460, 887), (480, 905), (500, 926), (520, 949),
        (540, 972), (560, 995), (580, 1018), (600, 1036), (624, 1050),
    ])
    lower_pts_1k = to_1k([
        (276, 856), (298, 885), (320, 904), (340, 919), (360, 933),
        (380, 948), (400, 962), (420, 976), (440, 990), (460, 1004),
        (480, 1018), (500, 1032), (520, 1046), (540, 1063), (560, 1083),
        (580, 1108), (600, 1134), (624, 1164),
    ])
    yT_1k = trace_horizontal_ink_curve(ref_1k, upper_pts_1k, search_half=10)
    yB_1k = trace_horizontal_ink_curve(ref_1k, lower_pts_1k, search_half=10)
    yT_2d = yT_1k[xx1k]
    yB_2d = yB_1k[xx1k]

    # Knee-cap smooth blend cap: reaches 100% opaque BEFORE the rounded knee-stump outline on clean_back (s_shin ~ +45 at 1K),
    # fading smoothly from s_shin_1k = -65 to +15 right over the untouched foreground kneecap dome!
    knee_cap_fade_1k = smoothstep_np(-65.0, 15.0, s_shin_1k)

    # Crisp 2.4px AA at 1K (= silky 1.1px AA at 756x1344!) along BOTH upper & lower original ink outlines!
    x_min_1k = lower_pts_1k[0][0]
    x_max_1k = upper_pts_1k[-1][0]
    aa_T = smoothstep_np(yT_2d - 3.2, yT_2d + 0.6, yy1k.astype(np.float32))
    aa_B = smoothstep_np(yB_2d + 3.2, yB_2d - 0.6, yy1k.astype(np.float32))
    # Where clean_back is pure white: strictly restrict calf zone (xx <= x_max_1k) inside traced [yT_2d..yB_2d]
    # so ZERO floor shadow beneath the calf can ever enter air_cc!
    in_x_calf = ((xx1k >= x_min_1k) & (xx1k <= x_max_1k)).astype(np.float32)
    calf_a_1k = aa_T * aa_B * knee_cap_fade_1k * in_x_calf

    fg_over_air_clean = fg_over_air & ((xx1k > x_max_1k - 6) | ((yy1k >= yT_2d - 3.0) & (yy1k <= yB_2d + 3.0)))

    # Keep ONLY main connected component of fg_over_air_clean (stiletto + lower shin) to drop any tiny distant speck!
    air_cc = np.zeros_like(fg_over_air_clean)
    sx_a = int(round((645.0 / sx - roi_info["x0"]) / roi_info["size"] * ROI_SIZE))
    sy_a = int(round((1125.0 / sy - roi_info["y0"]) / roi_info["size"] * ROI_SIZE))
    if fg_over_air_clean[sy_a, sx_a]:
        qa = deque([(sy_a, sx_a)])
        air_cc[sy_a, sx_a] = True
        while qa:
            cy, cx = qa.popleft()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < ROI_SIZE and 0 <= nx < ROI_SIZE and fg_over_air_clean[ny, nx] and not air_cc[ny, nx]:
                    air_cc[ny, nx] = True
                    qa.append((ny, nx))

    air_a_1k = np.where(air_cc, ref_rgba_1k[..., 3].astype(np.float32) / 255.0, 0.0)
    fg_a_1k = np.maximum(calf_a_1k * (ref_rgba_1k[..., 3].astype(np.float32) / 255.0), air_a_1k)

    leg_rgba_1k = np.zeros((ROI_SIZE, ROI_SIZE, 4), dtype=np.uint8)
    leg_rgba_1k[..., :3] = ref_rgba_1k[..., :3]
    leg_rgba_1k[..., 3] = np.clip(fg_a_1k * 255.0, 0, 255).astype(np.uint8)
    leg_rgba_1k = bleed_rgb_into_transparent(leg_rgba_1k, passes=5, solid_thresh=200)

    leg_sub, _ = map_roi_to_target(leg_rgba_1k, roi_info, w, h)
    leg_fg = np.zeros_like(body_rgba)
    leg_fg[ty0:ty1, tx0:tx1] = leg_sub
    leg_fg = bleed_rgb_into_transparent(leg_fg, passes=4, solid_thresh=200)

    ys_l, xs_l = np.where(leg_fg[..., 3] > 10)
    pad_x, pad_y = 18, 22
    leg_uv_bounds = [
        round(max(0, int(xs_l.min()) - pad_x) / w, 4),
        round(max(0, int(ys_l.min()) - pad_y) / h, 4),
        round(min(w - 1, int(xs_l.max()) + pad_x) / w, 4),
        round(min(h - 1, int(ys_l.max()) + pad_y) / h, 4),
    ]
    return body_bg_u8, leg_fg, leg_uv_bounds


def extract_all():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rois = json.loads((WORK_DIR / "rois_meta.json").read_text(encoding="utf-8"))

    # =========================================================================
    # 1. Pose 3: purple_sofa (3:4 -> 900x1200)
    # =========================================================================
    im3 = Image.open(SRC_DIR / "08_p3_rb_a.jpg").convert("RGB").resize((900, 1200), Image.LANCZOS)
    rgb3 = np.array(im3, dtype=np.float32)
    bg3, dist3 = flood_bg_mask(
        rgb3, thresh=14.0,
        interior_seeds=[(0.131, 0.288), (0.138, 0.295), (0.145, 0.285), (0.138, 0.318), (0.316, 0.256), (0.320, 0.295)],
        shadow_luma=244.0
    )
    bg3, rem3 = clean_enclosed_hair_white_pockets(rgb3, bg3, (0.08, 0.14, 0.36, 0.36), (0.232, 0.262, 0.048, 0.056, 0.75))
    rgba3 = make_clean_rgba(rgb3, bg3, dist3)

    # AI-Diff Feet Split (fixes Fig 4 chewed instep edge!)
    p3_feet_ref = np.asarray(Image.open(WORK_DIR / "p3_feet_ref.png").convert("RGB"), dtype=np.float32)
    p3_feet_clean = Image.open(WORK_DIR / "p3_feet_clean_sofa.jpg")
    sofa_body_feet_done, sofa_feet = split_sofa_feet_ai_diff(rgba3, rois["p3_feet"], p3_feet_ref, p3_feet_clean)

    # AI-Diff Head/Body Split (fixes Fig 5 missing cheek outline + neck V-shadow + hair seam!)
    p3_upper_ref = np.asarray(Image.open(WORK_DIR / "p3_upper_ref.png").convert("RGB"), dtype=np.float32)
    p3_upper_hl = Image.open(WORK_DIR / "p3_upper_headless.jpg")
    sofa_body, sofa_head, sofa_head_uv, _ = extract_head_body_ai_diff(
        "purple_sofa", sofa_body_feet_done, rgb3, rois["p3_upper"], p3_upper_ref, p3_upper_hl,
        {
            "anchor_exclude_roi": (0.08, 0.08, 0.80, 0.74),
            "head_box_roi": (0.10, 0.12, 0.78, 0.76),
            "face_seed_roi": (0.45, 0.48),
            "face_box_roi": (0.28, 0.25, 0.65, 0.66),
            "eye_y_roi": 0.44,
            "ear_boxes_roi": [(0.28, 0.48, 0.37, 0.58), (0.56, 0.36, 0.66, 0.48)],
            "earring_centers_roi": [(0.35, 0.62), (0.60, 0.53)],
        }
    )

    # AI-Diff Native Open Mouth (fixes fake Python teeth + zero-overlap rim!)
    p3_face_ref = np.asarray(Image.open(WORK_DIR / "p3_face_ref.png").convert("RGB"), dtype=np.float32)
    p3_face_m = Image.open(WORK_DIR / "p3_face_mouth.jpg")
    sofa_mouth, sofa_mouth_uv, sofa_exact_muv, sofa_lip_top, sofa_rim_rx, sofa_rim_ry = extract_mouth_ai_diff(
        "purple_sofa", sofa_head, rois["p3_face"], p3_face_ref, p3_face_m,
        {
            "mouth_box_roi": (0.42, 0.53, 0.68, 0.72),
            "chin_guard_v_roi": 0.72,
            "head_tilt_rad": -0.326,
        }
    )
    Image.fromarray(sofa_body).save(OUT_DIR / "purple_sofa_body.png", optimize=True)
    Image.fromarray(sofa_head).save(OUT_DIR / "purple_sofa_head.png", optimize=True)
    Image.fromarray(sofa_mouth).save(OUT_DIR / "purple_sofa_mouth.png", optimize=True)
    Image.fromarray(sofa_feet).save(OUT_DIR / "purple_sofa_feet_fg.png", optimize=True)

    # =========================================================================
    # 2. Pose 4: purple_kneel (9:16 -> 756x1344)
    # =========================================================================
    im4 = Image.open(SRC_DIR / "08_p4_rb_a.jpg").convert("RGB").resize((756, 1344), Image.LANCZOS)
    rgb4 = np.array(im4, dtype=np.float32)
    bg4, dist4 = flood_bg_mask(
        rgb4, thresh=22.0,
        interior_seeds=[(0.665, 0.265), (0.705, 0.215), (0.268, 0.368), (0.675, 0.235), (0.386, 0.197), (0.395, 0.205), (0.405, 0.275)],
        shadow_luma=214.0, shadow_sat=18.0
    )
    bg4, rem4 = clean_enclosed_hair_white_pockets(rgb4, bg4, (0.32, 0.08, 0.72, 0.32), (0.502, 0.204, 0.050, 0.064, 0.5625))
    rgba4 = make_clean_rgba(rgb4, bg4, dist4)

    # AI-Diff Head/Body Split (fixes Fig 1, 2, 3: chin line, V-shadow, neck-hair seam, raised arm!)
    p4_upper_ref = np.asarray(Image.open(WORK_DIR / "p4_upper_ref.png").convert("RGB"), dtype=np.float32)
    p4_upper_hl = Image.open(WORK_DIR / "p4_upper_headless.jpg")
    kneel_body, kneel_head, kneel_head_uv, _ = extract_head_body_ai_diff(
        "purple_kneel", rgba4, rgb4, rois["p4_upper"], p4_upper_ref, p4_upper_hl,
        {
            "anchor_exclude_roi": (0.12, 0.08, 0.78, 0.74),
            "head_box_roi": (0.14, 0.12, 0.78, 0.76),
            "face_seed_roi": (0.44, 0.44),
            "face_box_roi": (0.28, 0.22, 0.62, 0.64),
            "eye_y_roi": 0.40,
            "ear_boxes_roi": [(0.26, 0.40, 0.35, 0.50), (0.55, 0.42, 0.64, 0.54)],
            "earring_centers_roi": [(0.33, 0.54), (0.57, 0.59)],
        }
    )

    p4_face_ref = np.asarray(Image.open(WORK_DIR / "p4_face_ref.png").convert("RGB"), dtype=np.float32)
    p4_face_m = Image.open(WORK_DIR / "p4_face_mouth.jpg")
    kneel_mouth, kneel_mouth_uv, kneel_exact_muv, kneel_lip_top, kneel_rim_rx, kneel_rim_ry = extract_mouth_ai_diff(
        "purple_kneel", kneel_head, rois["p4_face"], p4_face_ref, p4_face_m,
        {
            "mouth_box_roi": (0.34, 0.58, 0.62, 0.79),
            "chin_guard_v_roi": 0.80,
            "head_tilt_rad": 0.203,
        }
    )
    Image.fromarray(kneel_body).save(OUT_DIR / "purple_kneel.png", optimize=True)
    Image.fromarray(kneel_head).save(OUT_DIR / "purple_kneel_head.png", optimize=True)
    Image.fromarray(kneel_mouth).save(OUT_DIR / "purple_kneel_mouth.png", optimize=True)

    # =========================================================================
    # 3. Pose 5: purple_floor (9:16 -> 756x1344)
    # =========================================================================
    im5 = Image.open(SRC_DIR / "08_p5_rb_a.jpg").convert("RGB").resize((756, 1344), Image.LANCZOS)
    rgb5 = np.array(im5, dtype=np.float32)
    bg5, dist5 = flood_bg_mask(
        rgb5, thresh=24.0,
        interior_seeds=[
            (0.245, 0.515), (0.560, 0.300), (0.715, 0.625),
            (0.760, 0.740), (0.860, 0.770), (0.858, 0.793),
            (0.222, 0.205), (0.455, 0.215),
        ],
        shadow_luma=158.0, shadow_sat=18.0
    )
    bg5, rem5 = clean_enclosed_hair_white_pockets(rgb5, bg5, (0.18, 0.10, 0.48, 0.31), (0.358, 0.210, 0.045, 0.056, 0.5625))

    fg5 = ~bg5
    h5, w5 = fg5.shape
    vis = np.zeros_like(fg5)
    best_comp = []
    for y0 in range(0, h5, 4):
        for x0 in range(0, w5, 4):
            if fg5[y0, x0] and not vis[y0, x0]:
                comp = []
                q = deque([(y0, x0)])
                vis[y0, x0] = True
                while q:
                    cy, cx = q.popleft()
                    comp.append((cy, cx))
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h5 and 0 <= nx < w5 and fg5[ny, nx] and not vis[ny, nx]:
                            vis[ny, nx] = True
                            q.append((ny, nx))
                if len(comp) > len(best_comp):
                    best_comp = comp
    clean_bg5 = np.ones_like(bg5)
    for cy, cx in best_comp:
        clean_bg5[cy, cx] = False
    rgba5 = make_clean_rgba(rgb5, clean_bg5, dist5)

    p5_upper_ref = np.asarray(Image.open(WORK_DIR / "p5_upper_ref.png").convert("RGB"), dtype=np.float32)
    p5_upper_hl = Image.open(WORK_DIR / "p5_upper_headless.jpg")
    floor_body_raw, floor_head, floor_head_uv, floor_hand_fg = extract_head_body_ai_diff(
        "purple_floor", rgba5, rgb5, rois["p5_upper"], p5_upper_ref, p5_upper_hl,
        {
            "anchor_exclude_roi": (0.10, 0.06, 0.66, 0.72),
            "head_box_roi": (0.12, 0.08, 0.66, 0.72),
            "face_seed_roi": (0.45, 0.44),
            "face_box_roi": (0.30, 0.22, 0.60, 0.62),
            "eye_y_roi": 0.40,
            "ear_boxes_roi": [(0.28, 0.38, 0.36, 0.48), (0.55, 0.42, 0.62, 0.52)],
            "earring_centers_roi": [(0.32, 0.52), (0.56, 0.56)],
            "hand_box_roi": (0.56, 0.44, 0.80, 0.70),
            "hair_behind_fingers_v": [0.43, 0.48, 0.53, 0.58, 0.63],
            "hair_behind_fingers_u": [0.608, 0.612, 0.606, 0.594, 0.580],
        }
    )

    p5_legs_ref = np.asarray(Image.open(WORK_DIR / "p5_legs_ref.png").convert("RGB"), dtype=np.float32)
    p5_legs_clean = Image.open(WORK_DIR / "p5_legs_clean_back.jpg")
    floor_body, floor_leg_fg, floor_leg_uv = split_floor_leg_ai_diff(floor_body_raw, rois["p5_legs"], p5_legs_ref, p5_legs_clean)

    p5_face_ref = np.asarray(Image.open(WORK_DIR / "p5_face_ref.png").convert("RGB"), dtype=np.float32)
    p5_face_m = Image.open(WORK_DIR / "p5_face_mouth.jpg")
    floor_mouth, floor_mouth_uv, floor_exact_muv, floor_lip_top, floor_rim_rx, floor_rim_ry = extract_mouth_ai_diff(
        "purple_floor", floor_head, rois["p5_face"], p5_face_ref, p5_face_m,
        {
            "mouth_box_roi": (0.36, 0.60, 0.62, 0.80),
            "chin_guard_v_roi": 0.81,
            "head_tilt_rad": 0.240,
        }
    )
    Image.fromarray(floor_body).save(OUT_DIR / "purple_floor.png", optimize=True)
    Image.fromarray(floor_head).save(OUT_DIR / "purple_floor_head.png", optimize=True)
    Image.fromarray(floor_mouth).save(OUT_DIR / "purple_floor_mouth.png", optimize=True)
    Image.fromarray(floor_hand_fg).save(OUT_DIR / "purple_floor_hand_fg.png", optimize=True)
    Image.fromarray(floor_leg_fg).save(OUT_DIR / "purple_floor_leg_fg.png", optimize=True)

    manifest = {
        "purple_sofa": {
            "width": 900, "height": 1200, "aspect": 0.75,
            "head_uv_bounds": sofa_head_uv,
            "mouth_uv_bounds": sofa_mouth_uv,
            "neck_uv": [0.254, 0.318], "head_uv": [0.230, 0.255],
            "face_uv": [0.232, 0.262], "face_rx": 0.048, "face_ry": 0.056, "head_tilt_rad": -0.326,
            "chin_v": 0.312, "neck_bot_v": 0.348, "head_min_u": 0.065, "head_max_u": 0.345,
            "eye_L_uv": [0.195, 0.254], "eye_R_uv": [0.258, 0.238],
            "mouth_uv": sofa_exact_muv, "mouth_lip_top_dy": sofa_lip_top, "mouth_rim_rx": sofa_rim_rx, "mouth_rim_ry": sofa_rim_ry, "jaw_drop_scale": 0.0046,
            "earring_L_uv": [0.186, 0.314], "earring_R_uv": [0.292, 0.280],
            "hair_L_pivot_uv": [0.172, 0.240], "hair_R_pivot_uv": [0.286, 0.224],
            "hair_L_uv": [0.145, 0.285], "hair_R_uv": [0.312, 0.278],
            "bust_uv": [0.370, 0.415], "hip_uv": [0.525, 0.545],
            "ankle_F_uv": [0.760, 0.655], "toe_F_uv": [0.865, 0.710],
            "ankle_B_uv": [0.848, 0.638], "toe_B_uv": [0.945, 0.700],
            "calf_pivot_uv": [0.680, 0.520]
        },
        "purple_kneel": {
            "width": 756, "height": 1344, "aspect": 0.5625,
            "head_uv_bounds": kneel_head_uv,
            "mouth_uv_bounds": kneel_mouth_uv,
            "neck_uv": [0.498, 0.274], "head_uv": [0.515, 0.195],
            "face_uv": [0.502, 0.204], "face_rx": 0.050, "face_ry": 0.064, "head_tilt_rad": 0.203,
            "chin_v": 0.265, "neck_bot_v": 0.302, "head_min_u": 0.330, "head_max_u": 0.635,
            "eye_L_uv": [0.465, 0.185], "eye_R_uv": [0.560, 0.196],
            "mouth_uv": kneel_exact_muv, "mouth_lip_top_dy": kneel_lip_top, "mouth_rim_rx": kneel_rim_rx, "mouth_rim_ry": kneel_rim_ry, "jaw_drop_scale": 0.0048,
            "earring_L_uv": [0.432, 0.246], "earring_R_uv": [0.582, 0.264],
            "hair_L_pivot_uv": [0.422, 0.178], "hair_R_pivot_uv": [0.596, 0.188],
            "hair_L_uv": [0.388, 0.235], "hair_R_uv": [0.628, 0.230],
            "bust_uv": [0.420, 0.420], "waist_uv": [0.460, 0.545],
            "hip_uv": [0.625, 0.640], "arm_up_uv": [0.780, 0.210],
            "arm_collar_uv": [0.335, 0.312], "foot_uv": [0.835, 0.845]
        },
        "purple_floor": {
            "width": 756, "height": 1344, "aspect": 0.5625,
            "head_uv_bounds": floor_head_uv,
            "mouth_uv_bounds": floor_mouth_uv,
            "hand_uv_bounds": [0.415, 0.224, 0.560, 0.315],
            "leg_fg_uv_bounds": floor_leg_uv,
            "neck_uv": [0.351, 0.268], "head_uv": [0.355, 0.195],
            "face_uv": [0.358, 0.210], "face_rx": 0.045, "face_ry": 0.056, "head_tilt_rad": 0.240,
            "chin_v": 0.260, "neck_bot_v": 0.294, "head_min_u": 0.190, "head_max_u": 0.435,
            "eye_L_uv": [0.328, 0.194], "eye_R_uv": [0.408, 0.205],
            "mouth_uv": floor_exact_muv, "mouth_lip_top_dy": floor_lip_top, "mouth_rim_rx": floor_rim_rx, "mouth_rim_ry": floor_rim_ry, "jaw_drop_scale": 0.0046,
            "earring_L_uv": [0.281, 0.238], "earring_R_uv": [0.412, 0.252],
            "hair_L_pivot_uv": [0.278, 0.185], "hair_R_pivot_uv": [0.425, 0.198],
            "hair_L_uv": [0.238, 0.228], "hair_R_uv": [0.438, 0.205],
            "bust_uv": [0.340, 0.375], "hip_uv": [0.540, 0.520],
            "support_hand_uv": [0.120, 0.595], "arm_collar_uv": [0.470, 0.250],
            "knee_fg_uv": [0.426, 0.631],
            "ankle_fg_uv": [0.823, 0.817],
            "heel_fg_uv": [0.884, 0.865]
        }
    }
    with open(OUT_DIR / "purple_poses_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    print("AI-Diff extraction complete!")
    print("Head UV bounds:", sofa_head_uv, kneel_head_uv, floor_head_uv)
    print("Mouth UV bounds:", sofa_mouth_uv, kneel_mouth_uv, floor_mouth_uv)
    print("Mouth exact UV:", sofa_exact_muv, kneel_exact_muv, floor_exact_muv)
    print("Mouth lip_top_dy:", sofa_lip_top, kneel_lip_top, floor_lip_top)


if __name__ == "__main__":
    extract_all()
