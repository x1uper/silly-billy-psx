#!/usr/bin/env python3
"""
convert_cr7.py - Converts the Psych Engine mod "CR7 / SIU" into PSXFunkin assets.

Usage (from the PSXFunkin repo root):
    python3 tools/cr7port/convert_cr7.py <extracted Cr7/SIU folder>

Needs: Python 3.8+, Pillow, numpy
Generates (already committed in this repo, only re-run if you change the art):
    iso/cristiano/*.png (+ .png.txt)   opponent sprites (8bpp)
    iso/cr7/back0.png   (+ .png.txt)   stadium background (8bpp)
    iso/cr7/hud1.png    (+ .png.txt)   health bar + BF/Cristiano icons (4bpp)
    iso/chart/cr7*.json                charts (3 difficulties)
    iso/music/cr7/*                    Inst/Voices + cr7.txt for funkinmuspak
    tools/cr7port/cristiano_frames.h   frame table used by src/character/cristiano.c
"""
import json, os, re, shutil, sys
from PIL import Image
import numpy as np

SRC = sys.argv[1] if len(sys.argv) > 1 else "Cr7/SIU"
MODS = os.path.join(SRC, "mods")
ASSETS = os.path.join(SRC, "assets")

def snap5(arr):
    """Snap to 5-bit precision the same way funkintimpak does (c / 8)."""
    return (arr & 0xF8).astype(np.uint8)

def quantize_rgba(img, ncolors, dither=Image.Dither.FLOYDSTEINBERG):
    """Quantize an RGBA image to <= ncolors-1 opaque colours + transparent."""
    a = np.array(img.convert("RGBA"))
    mask = a[..., 3] >= 128
    rgb = snap5(a[..., :3])
    if mask.sum() == 0:
        out = np.zeros_like(a); return Image.fromarray(out, "RGBA")
    strip = Image.fromarray(rgb[mask].reshape(-1, 1, 3), "RGB")
    pal_img = strip.quantize(colors=ncolors - 1, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    full = Image.fromarray(rgb, "RGB").quantize(palette=pal_img, dither=dither)
    pal = np.array(full.getpalette()[:3 * 256], dtype=np.uint8).reshape(-1, 3)
    out = np.zeros_like(a)
    idx = np.array(full)
    out[..., :3] = snap5(pal[idx])
    out[..., 3] = np.where(mask, 255, 0)
    out[~mask, :3] = 0
    # sanity: count unique 5-bit colours
    uniq = {tuple(c) for c in (out[mask][:, :3] >> 3)}
    assert len(uniq) <= ncolors - 1, (len(uniq), ncolors)
    return Image.fromarray(out, "RGBA")

def write_txt(png, x, y, px, py, bpp):
    with open(png + ".txt", "w", newline="\r\n") as f:
        f.write("%d %d %d %d %d\n" % (x, y, px, py, bpp))

# ------------------------------------------------------------------ Cristiano
def convert_cristiano(scale=0.42):
    xml = open(os.path.join(MODS, "images/characters/Cristiano.xml"), encoding="utf-8").read()
    atlas = Image.open(os.path.join(MODS, "images/characters/Cristiano.png")).convert("RGBA")
    subs = []
    for s in re.findall(r"<SubTexture ([^>]*)/>", xml):
        d = dict(re.findall(r'(\w+)="([^"]*)"', s))
        subs.append((d["name"], int(d["x"]), int(d["y"]), int(d["width"]), int(d["height"]),
                     int(d.get("frameX", 0)), int(d.get("frameY", 0)),
                     int(d.get("frameWidth", d["width"])), int(d.get("frameHeight", d["height"]))))
    anims = {}
    for n, *rest in subs:
        anims.setdefault(re.sub(r"\d+$", "", n), []).append(tuple(rest))
    uniq = {}
    frame_imgs = []   # (anim, img, anchor)
    anim_seq = {}
    for anim in ("idle", "left", "down", "up", "right"):
        seq = []
        for key in anims[anim]:
            if key not in uniq:
                x, y, w, h, fx, fy, fw, fh = key
                canvas = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
                canvas.paste(atlas.crop((x, y, x + w, y + h)), (-fx, -fy))
                sw, sh = max(1, round(fw * scale)), max(1, round(fh * scale))
                small = canvas.resize((sw, sh), Image.LANCZOS)
                al = np.array(small)[..., 3] >= 128
                ys, xs = np.where(al)
                x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
                crop = small.crop((x0, y0, x1, y1))
                anchor = (sw // 2 - x0, sh - y0)
                uniq[key] = len(frame_imgs)
                frame_imgs.append((anim, crop, anchor))
            seq.append(uniq[key])
        anim_seq[anim] = seq

    # pack per animation into 256x256 pages (simple shelf packer)
    os.makedirs("iso/cristiano", exist_ok=True)
    for f in os.listdir("iso/cristiano"):
        os.remove(os.path.join("iso/cristiano", f))
    pages = []   # (name, [frame ids])
    counters = {}
    placed = {}  # frame id -> (page_name, x, y)
    for anim in ("idle", "left", "down", "up", "right"):
        ids = []
        [ids.append(i) for i in anim_seq[anim] if i not in ids]
        cur = None
        for fid in ids:
            img = frame_imgs[fid][1]
            while True:
                if cur is None:
                    n = counters.get(anim, 0); counters[anim] = n + 1
                    name = anim + (str(n) if anim == "idle" else "")
                    if anim != "idle" and n > 0: name = "%s%d" % (anim, n)
                    cur = dict(name=name, frames=[], shelf_y=0, shelf_h=0, x=0)
                    pages.append(cur)
                w, h = img.size
                if cur["x"] + w > 256:
                    cur["shelf_y"] += cur["shelf_h"]; cur["shelf_h"] = 0; cur["x"] = 0
                if cur["shelf_y"] + h > 256 or w > 256:
                    cur = None; continue
                placed[fid] = (cur["name"], cur["x"], cur["shelf_y"])
                cur["frames"].append(fid)
                cur["x"] += w; cur["shelf_h"] = max(cur["shelf_h"], h)
                break
    for pg in pages:
        H = pg["shelf_y"] + pg["shelf_h"]
        W = max(placed[f][1] + frame_imgs[f][1].size[0] for f in pg["frames"])
        W += W & 1
        sheet = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for f in pg["frames"]:
            _, x, y = placed[f]
            sheet.paste(frame_imgs[f][1], (x, y))
        sheet = quantize_rgba(sheet, 256)
        path = "iso/cristiano/%s.png" % pg["name"]
        sheet.save(path)
        write_txt(path, 448, 256, 0, 481, 8)
        pg["size"] = (W, H)

    # C table
    names = [p["name"] for p in pages]
    lines = ["/* Generated by tools/cr7port/convert_cr7.py - Cristiano frame table */"]
    lines.append("enum\n{")
    for p in pages:
        lines.append("\tCristiano_ArcMain_%s," % p["name"].capitalize())
    lines.append("\t\n\tCristiano_Arc_Max,\n};\n")
    lines.append("static const CharFrame char_cristiano_frame[] = {")
    for fid, (anim, img, anchor) in enumerate(frame_imgs):
        pn, x, y = placed[fid]
        w, h = img.size
        lines.append("\t{Cristiano_ArcMain_%s, {%3d, %3d, %3d, %3d}, {%3d, %3d}}, //%d %s" %
                     (pn.capitalize(), x, y, w, h, anchor[0], anchor[1], fid, anim))
    lines.append("};\n")
    lines.append("//Page file names, in enum order")
    lines.append("#define CRISTIANO_PAGE_FILES \\")
    for n in names:
        lines.append('\t"%s.tim", \\' % n)
    lines.append("\tNULL")
    lines.append("")
    lines.append("//Animation scripts (24 fps source: one entry per 1/24s)")
    for anim, c in (("idle", "Idle"), ("left", "Left"), ("down", "Down"), ("up", "Up"), ("right", "Right")):
        seq = anim_seq[anim]
        if anim == "idle":
            body = ",".join(str(i) for i in seq)
            lines.append("#define CRISTIANO_ANIM_IDLE %s, ASCR_BACK, 1" % body)
        else:
            body = ",".join(str(i) for i in seq)
            lines.append("#define CRISTIANO_ANIM_%s %s, ASCR_BACK, 1" % (anim.upper(), body))
    open("tools/cr7port/cristiano_frames.h", "w", newline="\r\n").write("\n".join(lines) + "\n")
    # also copy into the character source directory name expected by cristiano.c
    shutil.copy("tools/cr7port/cristiano_frames.h", "src/character/cristiano_frames.h")
    return pages

# ------------------------------------------------------------------ Stadium
def convert_stage():
    os.makedirs("iso/cr7", exist_ok=True)
    im = Image.open(os.path.join(MODS, "images/stadio.png")).convert("RGBA")
    im = im.resize((256, 256), Image.LANCZOS)
    q = quantize_rgba(im, 256)
    q.save("iso/cr7/back0.png")
    write_txt("iso/cr7/back0.png", 576, 0, 0, 482, 8)

# ------------------------------------------------------------------ HUD
def icon_pair(path):
    im = Image.open(path).convert("RGBA")
    half = im.width // 2
    out = []
    for i in range(2):
        part = im.crop((i * half, 0, (i + 1) * half, im.height))
        bb = part.getbbox()
        part = part.crop(bb)
        part.thumbnail((22, 22), Image.LANCZOS)
        tile = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
        tile.paste(part, ((24 - part.width) // 2, (24 - part.height) // 2), part)
        out.append(tile)
    return out

def bf_icons_from_repo():
    """Hand-made pixel BF icons shipped with the repo (iso/week1/hud1.png), if present."""
    path = "iso/week1/hud1.png"
    if not os.path.exists(path):
        return None
    im = Image.open(path).convert("RGBA")
    a = np.array(im)[..., 3] >= 128
    ys = np.where(a[:32].any(1))[0]
    if len(ys) == 0:
        return None
    band = im.crop((0, ys.min(), im.width, ys.max() + 1))
    ba = np.array(band)[..., 3] >= 128
    cols = ba.any(0); segs = []; st = None
    for x, v in enumerate(cols):
        if v and st is None: st = x
        if not v and st is not None: segs.append((st, x)); st = None
    if st is not None: segs.append((st, len(cols)))
    if len(segs) < 2:
        return None
    out = []
    for (x0, x1) in segs[:2]:
        face = band.crop((x0, 0, x1, band.height))
        tile = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
        tile.paste(face, ((24 - face.width) // 2, (24 - face.height) // 2))
        out.append(tile)
    return out

def convert_hud():
    bf = bf_icons_from_repo() or icon_pair(os.path.join(ASSETS, "images/icons/icon-bf.png"))
    cr = icon_pair(os.path.join(MODS, "images/icons/icon-cristiano.png"))
    # health_i 0 = BF, 1 = Cristiano   (x = (i%5)*48 + dying*24, y = 16)
    bf_sheet = Image.new("RGBA", (256, 40), (0, 0, 0, 0))
    bf_sheet.paste(bf[0], (0, 16)); bf_sheet.paste(bf[1], (24, 16))
    cr_sheet = Image.new("RGBA", (256, 40), (0, 0, 0, 0))
    cr_sheet.paste(cr[0], (48, 16)); cr_sheet.paste(cr[1], (72, 16))
    bfa = np.array(bf_sheet)
    nbf = len({tuple(c[:3] >> 3) for c in bfa.reshape(-1, 4) if c[3] >= 128})
    ncr = max(2, 15 - 2 - nbf)          # 16-colour palette: transparent + 2 bars + BF + Cristiano
    bfq = quantize_rgba(bf_sheet, nbf + 1, Image.Dither.NONE) if nbf > 14 else bf_sheet
    crq = quantize_rgba(cr_sheet, ncr + 1, Image.Dither.NONE)
    a = np.array(bfq); b = np.array(crq)
    m = b[..., 3] >= 128
    a[m] = b[m]
    # bars: row 0 = opponent colour (Cristiano: white), row 1 = player (BF: 49,176,209)
    a[0:8, :, :3] = (248, 248, 248); a[0:8, :, 3] = 255
    a[8:16, :, :3] = (48, 176, 208); a[8:16, :, 3] = 255
    cols = {tuple(c[:3] >> 3) for c in a.reshape(-1, 4) if c[3] >= 128}
    assert len(cols) <= 15, len(cols)
    Image.fromarray(a, "RGBA").save("iso/cr7/hud1.png")
    write_txt("iso/cr7/hud1.png", 320, 256, 0, 510, 4)

# ------------------------------------------------------------------ Chart + music
def convert_chart_music():
    for src, dst in (("cr7-easy", "cr7-easy"), ("cr7", "cr7"), ("cr7-hard", "cr7-hard")):
        shutil.copy(os.path.join(MODS, "data/cr7/%s.json" % src), "iso/chart/%s.json" % dst)
    os.makedirs("iso/music/cr7", exist_ok=True)
    for f in ("Inst.ogg", "Voices.ogg"):
        shutil.copy(os.path.join(MODS, "songs/cr7", f), "iso/music/cr7/" + f)
    with open("iso/music/cr7/cr7.txt", "w", newline="\r\n") as f:
        f.write('3\n"Inst.ogg" 1.0 0.0\n"Inst.ogg" 0.0 1.0\n"Voices.ogg" 0.5 0.5\n0\n')

if __name__ == "__main__":
    pages = convert_cristiano()
    for p in pages:
        print("page", p["name"], p["size"], len(p["frames"]), "frames")
    convert_stage()
    convert_hud()
    convert_chart_music()
    print("done")
