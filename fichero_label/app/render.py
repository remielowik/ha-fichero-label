"""Turn text into a label bitmap: main text as large as fits and centred,
optionally with a small text in the top-left corner.

The printer is 1-bit (each dot black or white). Text is rendered at the
printer's own resolution with the font's hinting (so stems snap to whole
dots), antialiased, then thresholded to solid black and white.
"""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps

FONT_DIR = "/fonts"
# key -> (label, file). Heavy weights survive a 1-bit thermal head best.
FONTS = {
    "dejavu": ("DejaVu Sans Bold", "DejaVuSans-Bold.ttf"),
    "dejavu-condensed": ("DejaVu Sans Condensed Bold", "DejaVuSansCondensed-Bold.ttf"),
    "roboto": ("Roboto Black", "Roboto-Black.ttf"),
    "lato": ("Lato Black", "Lato-Black.ttf"),
    "opensans": ("Open Sans ExtraBold", "OpenSans-ExtraBold.ttf"),
    "montserrat": ("Montserrat ExtraBold", "Montserrat-ExtraBold.otf"),
    "liberation": ("Liberation Sans Bold", "LiberationSans-Bold.ttf"),
}
DEFAULT_FONT = "dejavu"

DOTS_PER_MM = 8          # 203 dpi
HEAD_PX = 96             # printhead width in dots (12 mm)
MAX_LINES = 4
CORNER_GAP_MM = 1        # free space between corner text and main text
MIN_SIZE = 6
_MEASURE = ImageDraw.Draw(Image.new("L", (1, 1)))


@lru_cache(maxsize=1024)
def _font(key: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(f"{FONT_DIR}/{FONTS[key][1]}", size)


def _spacing(size: int) -> int:
    return max(1, round(size * 0.12))


def _bbox(key: str, block: str, size: int):
    return _MEASURE.multiline_textbbox(
        (0, 0), block, font=_font(key, size), spacing=_spacing(size), align="center"
    )


def _draw(draw, xy, key: str, block: str, size: int, align: str = "center"):
    # Whole-dot positions keep the hinted stems aligned to the dot grid.
    draw.multiline_text(
        (round(xy[0]), round(xy[1])), block, font=_font(key, size), fill=0,
        spacing=_spacing(size), align=align,
    )


def _balanced_split(key: str, words: list[str], k: int) -> str:
    """Split words into k lines so the widest line is as narrow as possible."""
    font = _font(key, 40)
    n = len(words)
    width = {}
    for i in range(n):
        for j in range(i + 1, n + 1):
            width[i, j] = font.getlength(" ".join(words[i:j]))
    inf = float("inf")
    best = [[inf] * (n + 1) for _ in range(k + 1)]
    cut = [[0] * (n + 1) for _ in range(k + 1)]
    best[0][0] = 0
    for c in range(1, k + 1):
        for j in range(1, n + 1):
            for i in range(c - 1, j):
                w = max(best[c - 1][i], width[i, j])
                if w < best[c][j]:
                    best[c][j], cut[c][j] = w, i
    lines, j = [], n
    for c in range(k, 0, -1):
        i = cut[c][j]
        lines.append(" ".join(words[i:j]))
        j = i
    return "\n".join(reversed(lines))


def _candidates(key: str, text: str) -> list[str]:
    if "\n" in text:
        return ["\n".join(ln.strip() for ln in text.strip().splitlines())]
    words = text.split()
    return [_balanced_split(key, words, k) for k in range(1, min(MAX_LINES, len(words)) + 1)]


def _largest_size(fits, block: str) -> int:
    """Largest font size for which fits() holds, or 0 if none does."""
    if not fits(block, MIN_SIZE):
        return 0
    lo, hi = MIN_SIZE, HEAD_PX * 2
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fits(block, mid):
            lo = mid
        else:
            hi = mid - 1
    return lo


def render_label(
    text: str,
    length_mm: float = 30,
    margin_mm: float = 1,
    corner: str = "",
    corner_size: int = 20,
    font: str = DEFAULT_FONT,
) -> Image.Image:
    """Landscape label image (length x 96 dots), mode '1', black on white."""
    key = font if font in FONTS else DEFAULT_FONT
    W, H = round(length_mm * DOTS_PER_MM), HEAD_PX
    m = round(margin_mm * DOTS_PER_MM)
    left, top, right, bottom = m, m, W - m, H - m
    canvas = Image.new("L", (W, H), 255)
    draw = ImageDraw.Draw(canvas)

    # Corner text: top-left. Shrunk if it would not fit; main text stays clear of it.
    keep_out = None  # (right edge, bottom edge) of the corner area
    corner = corner.strip()
    if corner:
        size = corner_size
        while size > MIN_SIZE:
            x0, y0, x1, y1 = _bbox(key, corner, size)
            if x1 - x0 <= right - left and y1 - y0 <= bottom - top:
                break
            size -= 1
        x0, y0, x1, y1 = _bbox(key, corner, size)
        _draw(draw, (left - x0, top - y0), key, corner, size, align="left")
        gap = CORNER_GAP_MM * DOTS_PER_MM
        keep_out = (left + (x1 - x0) + gap, top + (y1 - y0) + gap)

    text = text.strip()
    if text:
        def overlaps_corner(bw):
            return keep_out is not None and (W - bw) / 2 < keep_out[0]

        def fits(block, size):
            x0, y0, x1, y1 = _bbox(key, block, size)
            bw, bh = x1 - x0, y1 - y0
            if bw > right - left or bh > bottom - top:
                return False
            # Horizontally centred; if it reaches under the corner text it
            # has to fit in the space below it.
            return not (overlaps_corner(bw) and bh > bottom - keep_out[1])

        # Biggest font wins; on a tie prefer fewer lines.
        block, size = max(
            ((b, _largest_size(fits, b)) for b in _candidates(key, text)), key=lambda bs: bs[1]
        )
        if size:  # 0: no room left next to/below the corner text
            x0, y0, x1, y1 = _bbox(key, block, size)
            bw, bh = x1 - x0, y1 - y0
            y = (H - bh) / 2
            if overlaps_corner(bw):
                y = max(y, keep_out[1])  # as centred as possible, but below the corner
            _draw(draw, ((W - bw) / 2 - x0, y - y0), key, block, size)

    return canvas.point(lambda v: 0 if v < 128 else 255).convert("1", dither=Image.Dither.NONE)


def to_raster(label: Image.Image, flip: bool = False) -> tuple[bytes, int]:
    """Rotate the landscape label onto the printhead and pack it: 12 bytes/row, MSB first, 1 = black."""
    rotated = label.rotate(270 if flip else 90, expand=True)
    assert rotated.width == HEAD_PX
    packed = ImageOps.invert(rotated.convert("L")).convert("1", dither=Image.Dither.NONE).tobytes()
    return packed, rotated.height
