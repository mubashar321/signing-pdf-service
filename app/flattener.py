"""
Stateless data-field flattening. Draws the values a signer filled (text, date,
number, checkbox, radio, select) directly onto the PDF pages.

Must run BEFORE any signature is applied: pypdf rewrites the whole file, which
would invalidate an existing PAdES signature. The signing pipeline is therefore
always: flatten data -> prepare signature fields -> sign.
"""
import io

from reportlab.pdfgen import canvas as rl_canvas
from pypdf import PdfReader, PdfWriter

CHECK_TRUTHY = {"true", "1", "yes", "on", "checked", "x"}


def _draw_overlay(c, item: dict, page_w: float, page_h: float) -> None:
    value = item.get("value")
    if value in (None, "", False):
        return

    x = item["x"] * page_w
    top = item["y"] * page_h
    w = item["width"] * page_w
    h = item["height"] * page_h
    y_bottom = page_h - top - h  # PDF origin is bottom-left

    ftype = item.get("type", "text")

    if ftype in ("checkbox", "radio"):
        if str(value).strip().lower() in CHECK_TRUTHY:
            size = min(w, h) * 0.9
            c.setFont("Helvetica-Bold", size)
            c.drawCentredString(x + w / 2, y_bottom + (h - size) / 2 + size * 0.12, "X")
        return

    size = item.get("font_size") or min(max(h * 0.6, 6.0), 14.0)
    c.setFont("Helvetica", size)
    baseline = y_bottom + (h - size) / 2 + size * 0.2
    c.drawString(x + 2, baseline, str(value))


def flatten_values(pdf_bytes: bytes, overlays: list[dict]) -> bytes:
    """
    overlays: list of { page, x, y, width, height, type, value, font_size? }
    Coordinates are fractions of the page, top-left origin (same model as fields).
    """
    reader = PdfReader(io.BytesIO(pdf_bytes))

    by_page: dict[int, list[dict]] = {}
    for o in overlays:
        by_page.setdefault(int(o["page"]), []).append(o)

    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        if i in by_page:
            page_w = float(page.mediabox.width)
            page_h = float(page.mediabox.height)
            buf = io.BytesIO()
            c = rl_canvas.Canvas(buf, pagesize=(page_w, page_h))
            for item in by_page[i]:
                _draw_overlay(c, item, page_w, page_h)
            c.save()
            buf.seek(0)
            page.merge_page(PdfReader(buf).pages[0])
        writer.add_page(page)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
