from pathlib import Path
import sys
from collections import deque
from PIL import Image, ImageEnhance
import numpy as np

src = Path(sys.argv[1])
out = Path(sys.argv[2])
im = Image.open(src).convert('RGB')
# Crop away the watermark strip at the top and the thin black border line at the bottom.
x0, y0, x1, y1 = 0, 85, im.width, 1210
crop = im.crop((x0, y0, x1, y1))
a = np.asarray(crop).astype(np.int16)
h, w = a.shape[:2]
r, g, b = a[..., 0], a[..., 1], a[..., 2]
minc = a.min(axis=2)
maxc = a.max(axis=2)
# Background-like: near-white, low chroma. Colored watermark in the bottom-left
# is treated as background too; the carbon specimen itself is neutral grey.
bg_like = (minc > 222) & ((maxc - minc) < 34)
greens = (g >= r + 2) & (g >= b + 1) & (g > 110)
leftover_logo = np.zeros((h, w), dtype=bool)
ly0, ly1, lx1 = 900 - y0, 1020 - y0, 96
leftover_logo[ly0:ly1, :lx1] = (greens[ly0:ly1, :lx1] | bg_like[ly0:ly1, :lx1])
bg_like |= leftover_logo
# Flood-fill only from the border so white highlights inside the specimen stay opaque.
visited = np.zeros((h, w), dtype=bool)
q = deque()
for x in range(w):
    for y in (0, h - 1):
        if bg_like[y, x] and not visited[y, x]:
            visited[y, x] = True; q.append((y, x))
for y in range(h):
    for x in (0, w - 1):
        if bg_like[y, x] and not visited[y, x]:
            visited[y, x] = True; q.append((y, x))
while q:
    y, x = q.popleft()
    for dy, dx in ((1,0),(-1,0),(0,1),(0,-1)):
        ny, nx = y + dy, x + dx
        if 0 <= ny < h and 0 <= nx < w and bg_like[ny, nx] and not visited[ny, nx]:
            visited[ny, nx] = True
            q.append((ny, nx))
alpha = np.where(visited, 0, 255).astype(np.uint8)
# Clean the bottom-left watermark zone: remove any remaining green-dominant pixels there.
alpha[ly0:ly1, :lx1][greens[ly0:ly1, :lx1]] = 0
rgba = np.dstack([a.astype(np.uint8), alpha])
img = Image.fromarray(rgba, 'RGBA')
# Tight crop around the subject, then a small optical margin on a square canvas.
bbox = img.getbbox()
img = img.crop(bbox)
img = ImageEnhance.Contrast(img).enhance(1.06)
img = ImageEnhance.Brightness(img).enhance(1.03)
side = int(max(img.width, img.height) * 1.12)
canvas = Image.new('RGBA', (side, side), (0, 0, 0, 0))
canvas.alpha_composite(img, ((side - img.width) // 2, (side - img.height) // 2))
icon = canvas.resize((256, 256), Image.Resampling.LANCZOS)
out.parent.mkdir(parents=True, exist_ok=True)
icon.save(out, 'PNG', optimize=True)
# Also save a 72px preview on transparent checker-like dark background for visual review? No - keep only real icon in package; write preview outside package.
print('bbox', bbox, 'canvas', side, 'icon bytes', out.stat().st_size)
