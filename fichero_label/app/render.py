"""Turn text into a label bitmap: main text as large as fits and centred,
optionally with a small text in the top-left corner.

The printer is 1-bit (each dot black or white). Text is drawn antialiased at
SS x resolution, scaled down, then either thresholded (crisp) or dithered
(smoother-looking edges).
"""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps

FONT_PATH = "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"
DOTS_PER_MM = 8          # 203 dpi
HEAD_PX = 96             # printhead width in dots (12 mm)
MAX_LINES = 4
SS = 4                   # supersampling factor
CORNER_GAP_MM = 1        # free space between corner text and main text
_MEASURE = ImageDraw.Draw(Image.new("L", (1, 1)))


@lru_cache(maxsize=1024)
def _font(px: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, px)


def _spacing(size: int) -> int:
    return max(1, round(size * 0.12))


def _bbox(block: str, size: int):
    """Ink bounding box of a text block at font size `size` (dots), in SS coordinates."""
    return _MEASURE.multiline_textbbox(
        (0, 0), block, font=_font(size * SS), spacing=_spacing(size) * SS, align="center"
    )


def _draw(draw: ImageDraw.ImageDraw, xy, block: str, size: int, align: str = "center"):
    draw.multiline_text(
        xy, block, font=_font(size * SS), fill=0, spacing=_spacing(size) * SS, align=align
    )


def _balanced_split(words: list[str], k: int) -> str:
    """Split words into k lines so the widest line is as narrow as possible."""
    font = _font(40)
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


def _candidates(text: str) -> list[str]:
    if "\n" in text:
        return ["\n".join(ln.strip() for ln in text.strip().splitlines())]
    words = text.split()
    return [_balanced_split(words, k) for k in range(1, min(MAX_LINES, len(words)) + 1)]


def _largest_size(fits, block: str) -> int:
    lo, hi = 4, HEAD_PX * 2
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
    smooth: bool = True,
) -> Image.Image:
    """Landscape label image (length x 96 dots), mode '1', black on white."""
    w, h = round(length_mm * DOTS_PER_MM), HEAD_PX
    m = round(margin_mm * DOTS_PER_MM)
    W, H = w * SS, h * SS
    left, top, right, bottom = m * SS, m * SS, W - m * SS, H - m * SS
    canvas = Image.new("L", (W, H), 255)
    draw = ImageDraw.Draw(canvas)

    # Corner text: top-left, fixed size. Main text must stay clear of it.
    keep_out = None  # (right edge, bottom edge) of the corner area, SS coords
    corner = corner.strip()
    if corner:
        x0, y0, x1, y1 = _bbox(corner, corner_size)
        _draw(draw, (left - x0, top - y0), corner, corner_size, align="left")
        gap = CORNER_GAP_MM * DOTS_PER_MM * SS
        keep_out = (left + (x1 - x0) + gap, top + (y1 - y0) + gap)

    text = text.strip()
    if text:
        def overlaps_corner(bw):
            return keep_out is not None and (W - bw) / 2 < keep_out[0]

        def fits(block, size):
            x0, y0, x1, y1 = _bbox(block, size)
            bw, bh = x1 - x0, y1 - y0
            if bw > right - left or bh > bottom - top:
                return False
            # Horizontally centred; if it reaches under the corner text it
            # has to fit in the space below it.
            return not (overlaps_corner(bw) and bh > bottom - keep_out[1])

        # Biggest font wins; on a tie prefer fewer lines.
        block, size = max(
            ((b, _largest_size(fits, b)) for b in _candidates(text)), key=lambda bs: bs[1]
        )
        x0, y0, x1, y1 = _bbox(block, size)
        bw, bh = x1 - x0, y1 - y0
        y = (H - bh) / 2
        if overlaps_corner(bw):
            y = max(y, keep_out[1])  # as centred as possible, but below the corner
        _draw(draw, ((W - bw) / 2 - x0, y - y0), block, size)

    gray = canvas.reduce(SS)
    if smooth:
        return gray.convert("1")  # Floyd-Steinberg dithering of the soft edges
    return gray.point(lambda v: 255 if v >= 128 else 0).convert("1", dither=Image.Dither.NONE)


def to_raster(label: Image.Image, flip: bool = False) -> tuple[bytes, int]:
    """Rotate the landscape label onto the printhead and pack it: 12 bytes/row, MSB first, 1 = black."""
    rotated = label.rotate(270 if flip else 90, expand=True)
    assert rotated.width == HEAD_PX
    packed = ImageOps.invert(rotated.convert("L")).convert("1", dither=Image.Dither.NONE).tobytes()
    return packed, rotated.height
