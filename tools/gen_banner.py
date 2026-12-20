"""Nexus header banner 1300x372 from three in-game screenshots in images/ (not in git: they show the game).

    python tools/gen_banner.py      -> images/banner.png

Nexus puts the breadcrumbs and the mod title over the lower left quarter of the header: nothing important there.
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGES = os.path.join(ROOT, 'images')
FONT = r'C:\Windows\Fonts\bahnschrift.ttf'
W, H = 1300, 372

# (file, crop box in the 1920x1200 screenshot), left to right
PANELS = [
    ('screenshot-chemistry-station.jpg', (330, 0, 1730, 1200)),
    ('screenshot-chaise.png', (545, 120, 1686, 1100)),
    ('screenshot-chair.png', (514, 250, 1237, 870)),
]
TITLE = 'USE FURNITURE IN POWER ARMOR'
SUBTITLE = 'SIT  \u00b7  SLEEP  \u00b7  CRAFT'


def font(size, weight='Bold'):
    f = ImageFont.truetype(FONT, size)
    try:
        f.set_variation_by_name(weight)
    except (OSError, ValueError):
        pass
    return f


def fit(img, box, w, h):
    """crop box, then cover w x h keeping the aspect (centered)"""
    im = img.crop(box)
    s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def main():
    banner = Image.new('RGB', (W, H), 'black')
    widths = [W // 3 + (1 if i < W % 3 else 0) for i in range(3)]
    x = 0
    for (name, box), w in zip(PANELS, widths):
        banner.paste(fit(Image.open(os.path.join(IMAGES, name)).convert('RGB'), box, w, H), (x, 0))
        x += w
    # dark band behind the title at the top, fading down
    shade = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(shade)
    for y in range(H):
        d.line((0, y, W, y), fill=int(200 * max(0.0, 1 - y / 150) ** 1.6))
    banner = Image.composite(Image.new('RGB', (W, H), (8, 8, 10)), banner, shade)
    d = ImageDraw.Draw(banner, 'RGBA')
    x = 0
    for w in widths[:-1]:                       # thin separators between the panels
        x += w
        d.line((x, 0, x, H), fill=(0, 0, 0, 200), width=3)
    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    tf, sf = font(42), font(22, 'SemiBold')
    tw = ld.textlength(TITLE, font=tf)
    sw = ld.textlength(SUBTITLE, font=sf)
    ld.text(((W - tw) / 2, 14), TITLE, font=tf, fill=(240, 236, 226, 255))
    ld.text(((W - sw) / 2, 64), SUBTITLE, font=sf, fill=(232, 196, 120, 255))
    halo = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    halo.paste((0, 0, 0, 255), (0, 0), layer.split()[3].filter(ImageFilter.GaussianBlur(6)))
    banner.paste(halo, (0, 0), halo)
    banner.paste(layer, (0, 0), layer)
    out = os.path.join(IMAGES, 'banner.png')
    banner.save(out)
    print(out, banner.size)


if __name__ == '__main__':
    main()
