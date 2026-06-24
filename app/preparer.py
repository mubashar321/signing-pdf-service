import io
from pyhanko.sign import fields
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.pdf_utils.reader import PdfFileReader

from .schemas import FieldDef, FieldType, SIGNATURE_FIELD_TYPES


def _get_page_dimensions(reader: PdfFileReader, page_index: int) -> tuple[float, float]:
    """Returns (width, height) in PDF points for the given 0-indexed page."""
    kids = reader.root['/Pages']['/Kids']
    page = kids[page_index].get_object()
    mb = page['/MediaBox']
    return float(mb[2] - mb[0]), float(mb[3] - mb[1])


def embed_signature_fields(pdf_bytes: bytes, field_defs: list[FieldDef]) -> bytes:
    """
    Embeds empty AcroForm signature field placeholders into the PDF at the
    given percentage-based coordinates. Must be called before signing so each
    signer's field exists in the document.

    Only `signature`/`initials` fields become cryptographic signature fields.
    Data fields (text/date/checkbox/...) carry no placeholder here; their values
    are flattened onto the page at sign time (see flattener.py).
    """
    reader = PdfFileReader(io.BytesIO(pdf_bytes))
    writer = IncrementalPdfFileWriter(io.BytesIO(pdf_bytes))

    sig_fields = [f for f in field_defs if FieldType(f.type) in SIGNATURE_FIELD_TYPES]
    if not sig_fields:
        return pdf_bytes

    for f in sig_fields:
        page_w, page_h = _get_page_dimensions(reader, f.page)

        # PDF origin is bottom-left; browser origin is top-left — flip Y axis.
        x1 = f.x * page_w
        y2 = (1.0 - f.y) * page_h
        x2 = x1 + f.width * page_w
        y1 = y2 - f.height * page_h

        fields.append_signature_field(
            writer,
            fields.SigFieldSpec(
                sig_field_name=f.name,
                on_page=f.page,
                box=(x1, y1, x2, y2),
            ),
        )

    out = io.BytesIO()
    writer.write(out)
    out.seek(0)
    return out.read()
