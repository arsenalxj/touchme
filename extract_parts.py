import argparse
from collections import deque
from pathlib import Path
from PIL import Image, ImageFilter
import numpy as np

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "parts"

SOURCE_FILES = {
    "base": "kim_mijung_live2d_final.jpg",
    "body": "headless_body.jpg",
    "blink": "eyes_closed.jpg",
    "speak": "mouth_open.jpg",
}


def load_rgb(path):
    return np.array(Image.open(path).convert("RGB"), dtype=np.float32)


def find_shift_fft(ref_rgb, target_rgb, y_slice, x_slice):
    """Estimate integer/subpixel translation (dy, dx) to align target onto ref."""
    a = ref_rgb[y_slice, x_slice].mean(axis=2)
    b = target_rgb[y_slice, x_slice].mean(axis=2)
    # Use gradient magnitude to align crisp lineart accurately
    ga = np.hypot(np.diff(a, axis=1, prepend=a[:, :1]), np.diff(a, axis=0, prepend=a[:1, :]))
    gb = np.hypot(np.diff(b, axis=1, prepend=b[:, :1]), np.diff(b, axis=0, prepend=b[:1, :]))
    fa = np.fft.rfft2(ga)
    fb = np.fft.rfft2(gb)
    cross = fa * np.conj(fb)
    cross /= np.maximum(np.abs(cross), 1e-8)
    corr = np.fft.irfft2(cross, s=ga.shape)
    h, w = corr.shape
    idx = np.unravel_index(np.argmax(corr), corr.shape)
    dy = idx[0] if idx[0] <= h // 2 else idx[0] - h
    dx = idx[1] if idx[1] <= w // 2 else idx[1] - w
    return int(dy), int(dx)


def shift_image(rgb, dy, dx, fill=255.0):
    if dy == 0 and dx == 0:
        return rgb
    h, w, c = rgb.shape
    out = np.full((h, w, c), fill, dtype=rgb.dtype)
    src_y0 = max(0, -dy)
    src_y1 = min(h, h - dy)
    dst_y0 = max(0, dy)
    dst_y1 = dst_y0 + (src_y1 - src_y0)

    src_x0 = max(0, -dx)
    src_x1 = min(w, w - dx)
    dst_x0 = max(0, dx)
    dst_x1 = dst_x0 + (src_x1 - src_x0)
    out[dst_y0:dst_y1, dst_x0:dst_x1] = rgb[src_y0:src_y1, src_x0:src_x1]
    return out


def flood_fill_white_bg(rgb, thresh=18):
    """Flood-fill exterior white background from borders so white blouse stays solid."""
    h, w, _ = rgb.shape
    # Distance from pure white (255, 255, 255)
    dist = np.max(255.0 - rgb, axis=2)
    is_white = dist < thresh

    bg = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        if is_white[0, x]:
            bg[0, x] = True
            q.append((0, x))
        if is_white[h - 1, x]:
            bg[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if is_white[y, 0] and not bg[y, 0]:
            bg[y, 0] = True
            q.append((y, 0))
        if is_white[y, w - 1] and not bg[y, w - 1]:
            bg[y, w - 1] = True
            q.append((y, w - 1))

    # Also seed known exterior gap between knees/ankles and between arms/waist just in case
    # Flood fill 4-connected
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

    # Soft anti-aliased alpha along the 2px boundary touching bg
    fg = (~bg).astype(np.float32)
    bg_img = Image.fromarray((bg.astype(np.uint8) * 255))
    bg_dil1 = np.array(bg_img.filter(ImageFilter.MaxFilter(3))) > 0
    bg_dil2 = np.array(bg_img.filter(ImageFilter.MaxFilter(5))) > 0
    edge_band = (~bg) & bg_dil2

    alpha = fg.copy()
    # Slightly tighter fringe removal so dark hair/stockings have zero light halo on dark backgrounds
    soft_a = np.clip((dist - 16.0) / 72.0, 0.0, 1.0)
    is_light_edge = edge_band & (dist < 105.0)
    alpha[is_light_edge] = np.minimum(alpha[is_light_edge], soft_a[is_light_edge])
    # Slightly soften outermost 1px silhouette everywhere for clean AA
    outer1 = (~bg) & bg_dil1
    alpha[outer1] = np.minimum(alpha[outer1], np.clip((dist[outer1] - 14.0) / 52.0, 0.0, 0.92))

    # Alpha-bleeding color extension: replace semi-transparent/transparent border RGB with nearest solid interior color
    # This eliminates white halo fringes in WebGL linear texture sampling on dark backgrounds!
    solid = alpha > 0.85
    out_rgb = rgb.copy()
    filled = solid.copy()
    # Iteratively bleed solid interior colors outward 4 pixels into edge & transparent halo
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
    return rgba, bg


def extract_head_layer(base_rgb, base_rgba, body_rgb, body_bg):
    """Extract pixel-exact head + glasses + earrings + purple hair from base using diff against headless body."""
    h, w, _ = base_rgb.shape
    base_fg = base_rgba[..., 3] > 20

    # Pixel difference between base and headless body
    diff = np.max(np.abs(base_rgb - body_rgb), axis=2)

    # Locate top of neck stump in headless body
    body_ys, body_xs = np.where(~body_bg)
    neck_top_y = int(body_ys.min())
    print(f"Detected headless neck top y = {neck_top_y}")

    # Seed head region: everything above neck_top_y + 18 that is base_fg
    # Plus connected pixels down to y = neck_top_y + 115 where base differs significantly from body
    # (these are chin, jaw, earrings, and purple hair strands overlapping neck/collar/shoulders)
    head_max_y = min(h, neck_top_y + 125)
    head_cand = np.zeros((h, w), dtype=bool)
    head_cand[:neck_top_y + 2, :] = base_fg[:neck_top_y + 2, :]

    # Below neck_top_y: keep face/jaw above chin (~y <= 284), and below chin ONLY dark purple hair strands!
    # First detect chin bottom accurately around center x (360..396) where dark chin outline sits
    cx0, cx1 = w // 2 - 18, w // 2 + 18
    # Find skin/face transition around y=250..295 by locating the lowest high-diff pixel in center column
    center_diff = diff[240:305, cx0:cx1].mean(axis=1)
    chin_rel = np.where(center_diff > 18.0)[0]
    chin_y = int(240 + (chin_rel.max() if len(chin_rel) > 0 else 42))
    print(f"Detected chin bottom y = {chin_y}")

    sub_y0 = neck_top_y
    sub_y1 = min(h, chin_y + 52)

    r = base_rgb[:, :, 0]
    g = base_rgb[:, :, 1]
    b = base_rgb[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    # Dark purple hair pixels: clearly darker than white blouse (< 160 luma) and cooler/purple-tinted (b >= g - 2, not warm skin r - b > 35)
    is_hair_px = (luma < 158.0) & ((r - b) < 28.0) & base_fg

    # Upper band (neck_top_y .. chin_y): face, jaw, earrings, and hair (exclude white shirt collar edges on outer sides)
    upper_diff = (diff[sub_y0:chin_y + 2] > 24.0) & base_fg[sub_y0:chin_y + 2]
    upper_out = body_bg[sub_y0:chin_y + 2] & base_fg[sub_y0:chin_y + 2]
    # Restrict non-hair pixels in upper band to face/jaw horizontal span (within +/- 58px of center)
    xs_grid = np.arange(w)[None, :]
    in_face_x = np.abs(xs_grid - w // 2) < 58
    head_cand[sub_y0:chin_y + 2] = is_hair_px[sub_y0:chin_y + 2] | ((upper_diff | upper_out) & in_face_x)

    # Lower band (below chin_y): STRICTLY purple hair strands hanging past jawline (no white shirt shoulder lines!)
    head_cand[chin_y + 2:sub_y1] = is_hair_px[chin_y + 2:sub_y1] & (
        (diff[chin_y + 2:sub_y1] > 18.0) | body_bg[chin_y + 2:sub_y1]
    )

    # Restrict head horizontally around head center
    hy, hx = np.where(head_cand[:neck_top_y])
    hx_min, hx_max = int(hx.min()) - 20, int(hx.max()) + 20
    head_cand[:, :max(0, hx_min)] = False
    head_cand[:, min(w, hx_max):] = False

    # Keep only component connected to the top of the head!
    # Find a definite seed near top-center of head
    seed_y = int(hy.min()) + 25
    seed_xs = np.where(head_cand[seed_y])[0]
    seed_x = int(seed_xs[len(seed_xs) // 2])

    # Morphological closing on head_cand (small 3x3) to bridge tiny 1px lineart gaps along jawline
    cand_img = Image.fromarray((head_cand.astype(np.uint8) * 255))
    cand_closed = np.array(cand_img.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))) > 127
    cand_closed = cand_closed & base_fg

    connected = np.zeros((h, w), dtype=bool)
    q = deque([(seed_y, seed_x)])
    connected[seed_y, seed_x] = True
    while q:
        y, x = q.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and not connected[ny, nx] and cand_closed[ny, nx]:
                connected[ny, nx] = True
                q.append((ny, nx))

    # Fill any tiny interior holes inside the face/glasses/chin (flood fill from outside of `connected`)
    ext = np.zeros((h, w), dtype=bool)
    q2 = deque([(0, 0)])
    ext[0, 0] = True
    while q2:
        y, x = q2.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and not ext[ny, nx] and not connected[ny, nx]:
                ext[ny, nx] = True
                q2.append((ny, nx))
    head_mask = (~ext) & base_fg

    # Smooth feather (0.8px) ONLY along internal cut boundary (where head overlaps body), keep exterior alpha from base_rgba
    head_alpha_u8 = (head_mask.astype(np.uint8) * 255)
    head_alpha_soft = np.array(
        Image.fromarray(head_alpha_u8).filter(ImageFilter.GaussianBlur(radius=0.8)),
        dtype=np.float32,
    ) / 255.0

    # Combine with base_rgba exterior alpha so outer hair edge has clean decontaminated anti-aliasing
    final_alpha = np.minimum(base_rgba[..., 3].astype(np.float32) / 255.0, head_alpha_soft)
    # Sharpen interior of head mask so face stays 100% opaque
    eroded = np.array(Image.fromarray(head_alpha_u8).filter(ImageFilter.MinFilter(3))) > 127
    final_alpha[eroded] = base_rgba[eroded, 3].astype(np.float32) / 255.0

    head_rgba = base_rgba.copy()
    head_rgba[..., 3] = np.clip(final_alpha * 255.0, 0, 255).astype(np.uint8)

    # Remove enclosed pure-white background holes trapped between outer hair strands (outside face/eyes)
    # Face/eyes sit horizontally within +/-54px of center and y in 125..262
    yy_h, xx_h = np.indices((h, w))
    in_face_core = (np.abs(xx_h - w // 2) < 52) & (yy_h >= 122) & (yy_h <= 264)
    pure_white_hole = (np.max(255.0 - base_rgb, axis=2) < 20.0) & (~in_face_core) & (head_rgba[..., 3] > 0)
    if np.any(pure_white_hole):
        # Expand hole mask slightly for clean anti-aliased edge
        hole_dil = np.array(Image.fromarray((pure_white_hole.astype(np.uint8) * 255)).filter(ImageFilter.MaxFilter(3))) > 0
        head_rgba[pure_white_hole, 3] = 0
        # Soften 1px rim around cleared holes
        rim = hole_dil & (~pure_white_hole)
        head_rgba[rim, 3] = (head_rgba[rim, 3].astype(np.float32) * 0.45).astype(np.uint8)

    hy2, hx2 = np.where(head_rgba[..., 3] > 20)
    print(f"Extracted head_full bbox: x=[{hx2.min()},{hx2.max()}], y=[{hy2.min()},{hy2.max()}]")
    return head_rgba, (int(hx2.min()), int(hy2.min()), int(hx2.max()), int(hy2.max()))


def extract_diff_patch(base_rgb, variant_rgb, roi_box, name, diff_thresh=14.0, blur_r=4.0, dilate_size=9):
    """Extract a feathered local RGBA patch ONLY where variant differs from base inside roi_box."""
    h, w, _ = base_rgb.shape
    x0, y0, x1, y1 = roi_box
    diff = np.max(np.abs(variant_rgb - base_rgb), axis=2)

    mask = np.zeros((h, w), dtype=np.uint8)
    roi_diff = diff[y0:y1, x0:x1]
    mask[y0:y1, x0:x1] = (roi_diff > diff_thresh).astype(np.uint8) * 255

    # Dilate and softly blur for seamless feathering onto base face
    m_img = Image.fromarray(mask)
    m_img = m_img.filter(ImageFilter.MaxFilter(dilate_size))
    m_img = m_img.filter(ImageFilter.GaussianBlur(radius=blur_r))
    alpha = np.array(m_img, dtype=np.float32) / 255.0
    # Boost core opacity so closed eyelids / open mouth completely cover original
    alpha = np.clip(alpha * 1.45, 0.0, 1.0)

    # Zero outside roi_box with soft margin
    guard = np.zeros((h, w), dtype=np.float32)
    guard[y0:y1, x0:x1] = 1.0
    guard = np.array(Image.fromarray((guard * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=3.0))) / 255.0
    alpha *= guard

    patch = np.zeros((h, w, 4), dtype=np.uint8)
    patch[..., :3] = np.clip(variant_rgb, 0, 255).astype(np.uint8)
    patch[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)

    py, px = np.where(patch[..., 3] > 20)
    if len(py) > 0:
        print(f"Extracted {name} patch bbox: x=[{px.min()},{px.max()}], y=[{py.min()},{py.max()}], pixels={len(py)}")
    else:
        print(f"WARNING: {name} patch is empty!")
    return patch


def main():
    parser = argparse.ArgumentParser(description="Extract standing layers from four aligned character images.")
    for name, filename in SOURCE_FILES.items():
        parser.add_argument(f"--{name}", type=Path, default=ROOT / filename,
                            help=f"{name} source image (default: {filename} beside this script)")
    args = parser.parse_args()
    missing = [f"--{name} {path}" for name, path in vars(args).items() if not path.is_file()]
    if missing:
        parser.error("missing source images: " + ", ".join(missing))

    base_rgb = load_rgb(args.base)
    body_rgb = load_rgb(args.body)
    blink_rgb = load_rgb(args.blink)
    speak_rgb = load_rgb(args.speak)

    h, w, _ = base_rgb.shape
    print(f"Loaded images: {w}x{h}")

    # 1. Align variants to base using stable regions
    dy_b, dx_b = find_shift_fft(base_rgb, body_rgb, slice(420, 1250), slice(180, 580))
    print(f"Body shift vs base: dy={dy_b}, dx={dx_b}")
    body_rgb = shift_image(body_rgb, dy_b, dx_b)

    dy_e, dx_e = find_shift_fft(base_rgb, blink_rgb, slice(90, 340), slice(280, 480))
    print(f"Blink shift vs base: dy={dy_e}, dx={dx_e}")
    blink_rgb = shift_image(blink_rgb, dy_e, dx_e)

    dy_m, dx_m = find_shift_fft(base_rgb, speak_rgb, slice(90, 340), slice(280, 480))
    print(f"Speak shift vs base: dy={dy_m}, dx={dx_m}")
    speak_rgb = shift_image(speak_rgb, dy_m, dx_m)

    # 2. Flood-fill exterior white backgrounds
    base_rgba, base_bg = flood_fill_white_bg(base_rgb)
    body_rgba, body_bg = flood_fill_white_bg(body_rgb)

    OUT_DIR.mkdir(exist_ok=True)
    Image.fromarray(base_rgba).save(f"{OUT_DIR}/full_character_rgba.png")
    Image.fromarray(body_rgba).save(f"{OUT_DIR}/body_base.png")

    # 3. Extract pixel-exact head + glasses + hair
    head_rgba, head_bbox = extract_head_layer(base_rgb, base_rgba, body_rgb, body_bg)
    Image.fromarray(head_rgba).save(f"{OUT_DIR}/head_full.png")

    # 4. Extract local feathered blink & mouth patches inside head bbox
    hx0, hy0, hx1, hy1 = head_bbox
    head_h = hy1 - hy0
    head_w = hx1 - hx0
    # Eyes region: roughly 28%..62% of head height
    eye_roi = (hx0 + int(head_w * 0.14), hy0 + int(head_h * 0.28), hx1 - int(head_w * 0.14), hy0 + int(head_h * 0.62))
    # Mouth region: roughly 58%..84% of head height, center horizontally
    mouth_roi = (hx0 + int(head_w * 0.28), hy0 + int(head_h * 0.58), hx1 - int(head_w * 0.28), hy0 + int(head_h * 0.85))

    blink_patch = extract_diff_patch(base_rgb, blink_rgb, eye_roi, "eyes_closed", diff_thresh=14.0, blur_r=3.0, dilate_size=7)
    speak_patch = extract_diff_patch(base_rgb, speak_rgb, mouth_roi, "mouth_open", diff_thresh=14.0, blur_r=3.0, dilate_size=7)

    Image.fromarray(blink_patch).save(f"{OUT_DIR}/eyes_closed_patch.png")
    Image.fromarray(speak_patch).save(f"{OUT_DIR}/mouth_open_patch.png")

    # 5. Also create a clean visual QA contact sheet on dark/light checkerboard so we can visually inspect every extracted part!
    cw, ch = 378, 672  # half scale per panel
    sheet = Image.new("RGB", (cw * 5, ch), (235, 228, 232))

    # Draw subtle checkerboard pattern
    arr_s = np.array(sheet)
    yy, xx = np.indices((ch, cw * 5))
    cb = ((xx // 16) + (yy // 16)) % 2 == 0
    arr_s[cb] = [242, 237, 240]
    arr_s[~cb] = [218, 210, 216]
    sheet = Image.fromarray(arr_s)

    # Panel 1: body_base
    # Panel 2: head_full
    # Panel 3: recomposited (body_base + head_full) -> check zero seam!
    # Panel 4: recomposited + eyes_closed_patch
    # Panel 5: recomposited + mouth_open_patch
    p_body = Image.fromarray(body_rgba)
    p_head = Image.fromarray(head_rgba)
    p_comp = Image.alpha_composite(p_body, p_head)
    p_blink = Image.alpha_composite(p_comp, Image.fromarray(blink_patch))
    p_speak = Image.alpha_composite(p_comp, Image.fromarray(speak_patch))

    panels = [p_body, p_head, p_comp, p_blink, p_speak]
    for i, p in enumerate(panels):
        thumb = p.resize((cw, ch), Image.Resampling.LANCZOS)
        sheet.paste(thumb, (i * cw, 0), thumb)

    qa_path = f"{OUT_DIR}/qa_parts_preview.jpg"
    sheet.save(qa_path, quality=92)
    print(f"Saved QA preview sheet to {qa_path}")

    # 6. Head close-up QA: [head_full isolated, normal composite, head tilted +12 deg over body_base]
    crop_box = (210, 70, 546, 460)
    cw2, ch2 = crop_box[2] - crop_box[0], crop_box[3] - crop_box[1]
    closeup = Image.new("RGB", (cw2 * 3, ch2), (235, 228, 232))
    arr_c = np.array(closeup)
    yy2, xx2 = np.indices((ch2, cw2 * 3))
    cb2 = ((xx2 // 14) + (yy2 // 14)) % 2 == 0
    arr_c[cb2] = [242, 237, 240]
    arr_c[~cb2] = [218, 210, 216]
    closeup = Image.fromarray(arr_c)

    # Rotate head by 10 degrees around neck pivot (378, 268) to stress-test seam & neck inpainting
    p_head_rot = p_head.rotate(10, resample=Image.Resampling.BICUBIC, center=(378, 268))
    p_comp_rot = Image.alpha_composite(p_body, p_head_rot)

    for i, img_p in enumerate([p_head, p_comp, p_comp_rot]):
        sub = img_p.crop(crop_box)
        closeup.paste(sub, (i * cw2, 0), sub)
    closeup_path = f"{OUT_DIR}/qa_head_closeup.jpg"
    closeup.save(closeup_path, quality=94)
    print(f"Saved head closeup QA to {closeup_path}")


if __name__ == "__main__":
    main()
