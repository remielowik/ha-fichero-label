"""Small web app: one text field, live preview, print button."""

import asyncio
import io
import json
import logging
from pathlib import Path

from aiohttp import web
from PIL import Image

import printer
import render

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("fichero")

OPTIONS_FILE = Path("/data/options.json")
STATIC = Path(__file__).parent / "static"
DEFAULTS = {"address": "", "label_length_mm": 30, "density": 2, "margin_mm": 1, "flip": False}
MAX_TEXT = 200

print_lock = asyncio.Lock()


def options() -> dict:
    opts = dict(DEFAULTS)
    try:
        opts.update(json.loads(OPTIONS_FILE.read_text()))
    except FileNotFoundError:
        pass
    opts["address"] = (opts.get("address") or "").strip()
    return opts


MAX_CORNER = 40
PREVIEW_SCALE = 4


def _label(src):
    """Render from request parameters: text, corner, corner_right (both optional), corner_size, font."""
    o = options()
    try:
        corner_size = int(src.get("corner_size", 20))
    except (TypeError, ValueError):
        corner_size = 20
    img = render.render_label(
        str(src.get("text", ""))[:MAX_TEXT],
        o["label_length_mm"],
        o["margin_mm"],
        corner=str(src.get("corner", "") or "")[:MAX_CORNER],
        corner_size=max(8, min(60, corner_size)),
        font=str(src.get("font", "") or render.DEFAULT_FONT),
        corner_right=str(src.get("corner_right", "") or "")[:MAX_CORNER],
    )
    return img, o


async def index(_request):
    return web.FileResponse(STATIC / "index.html")


async def fonts(_request):
    return web.json_response({
        "default": render.DEFAULT_FONT,
        "fonts": [{"key": k, "label": label} for k, (label, _file) in render.FONTS.items()],
    })


async def preview(request):
    img, _ = _label(request.query)
    # Every dot becomes a crisp 4x4 block; the browser then scales it down
    # smoothly. Scaling the raw 1:1 image by an odd factor made dots uneven
    # and the text look dithered.
    img = img.resize((img.width * PREVIEW_SCALE, img.height * PREVIEW_SCALE), Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return web.Response(body=buf.getvalue(), content_type="image/png",
                        headers={"Cache-Control": "no-store"})


async def do_print(request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}
    text = str(body.get("text", "")).strip()
    if not text and not any(str(body.get(k, "") or "").strip() for k in ("corner", "corner_right")):
        return web.json_response({"ok": False, "error": "Type some text first"}, status=400)

    img, o = _label(body)
    raster, rows = render.to_raster(img, o["flip"])
    if print_lock.locked():
        return web.json_response({"ok": False, "error": "Already printing, try again in a moment"}, status=409)
    async with print_lock:
        log.info("Printing %r (%d rows)", text, rows)
        try:
            await printer.print_raster(o["address"], raster, rows, o["density"])
        except printer.PrinterError as e:
            log.error("%s", e)
            return web.json_response({"ok": False, "error": str(e)}, status=502)
    return web.json_response({"ok": True})


def make_app() -> web.Application:
    app = web.Application()
    app.add_routes([
        web.get("/", index),
        web.get("/api/preview", preview),
        web.get("/api/fonts", fonts),
        web.post("/api/print", do_print),
    ])
    return app


if __name__ == "__main__":
    log.info("Options: %s", options())
    web.run_app(make_app(), host="0.0.0.0", port=8099, access_log=None)
