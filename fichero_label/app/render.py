"""Turn a piece of text into a label bitmap, as large as fits, centred."""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps

FONT_PATH = "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"
DOTS_PER_MM = 8          # 203 dpi
HEAD_PX = 96             # printhead width in dots (12 mm)
MAX_LINES = 4
_MEASURE = ImageDraw.Draw(Image.new("1", (1, 1)))


@lru_cache(maxsize=256)
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size)


def _spacing(size: int) -> int:
    return max(1, round(size * 0.12))


def _block_bbox(block: str, size: int):
    return _MEASURE.multiline_textbbox(
        (0, 0), block, font=_font(size), spacing=_spacing(size), align="center"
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
    # best[c][j]: minimal widest line placing words[:j] on c lines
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
        lines = [ln.strip() for ln in text.strip().splitlines()]
        return ["\n".join(ln for ln in lines)]
    words = text.split()
    return [_balanced_split(words, k) for k in range(1, min(MAX_LINES, len(words)) + 1)]


def _largest_size(block: str, box_w: int, box_h: int) -> int:
    lo, hi = 4, 400
    while lo < hi:
        mid = (lo + hi + 1) // 2
        x0, y0, x1, y1 = _block_bbox(block, mid)
        if x1 - x0 <= box_w and y1 - y0 <= box_h:
            lo = mid
        else:
            hi = mid - 1
    return lo


def render_label(text: str, length_mm: float = 30, margin_mm: float = 1) -> Image.Image:
    """Landscape label image (length x 96 dots), mode '1', black text on white."""
    w = round(length_mm * DOTS_PER_MM)
    h = HEAD_PX
    m = round(margin_mm * DOTS_PER_MM)
    img = Image.new("1", (w, h), 1)
    text = text.strip()
    if not text:
        return img

    box_w, box_h = w - 2 * m, h - 2 * m
    # Biggest font wins; on a tie prefer fewer lines.
    block, size = max(
        ((b, _largest_size(b, box_w, box_h)) for b in _candidates(text)),
        key=lambda bs: bs[1],
    )
    x0, y0, x1, y1 = _block_bbox(block, size)
    x = (w - (x1 - x0)) / 2 - x0
    y = (h - (y1 - y0)) / 2 - y0
    draw = ImageDraw.Draw(img)
    draw.fontmode = "1"  # no antialiasing: crisp thermal output
    draw.multiline_text(
        (x, y), block, font=_font(size), fill=0, spacing=_spacing(size), align="center"
    )
    return img


def to_raster(label: Image.Image, flip: bool = False) -> tuple[bytes, int]:
    """Rotate the landscape label onto the printhead and pack it: 12 bytes/row, MSB first, 1 = black."""
    rotated = label.rotate(270 if flip else 90, expand=True)
    assert rotated.width == HEAD_PX
    packed = ImageOps.invert(rotated.convert("L")).convert("1").tobytes()
    return packed, rotated.height
