import base64
import io
import os
from functools import lru_cache
from typing import Optional

from PIL import Image
from pyhanko.pdf_utils.images import PdfImage
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.pdf_utils.layout import SimpleBoxLayoutRule, AxisAlignment, InnerScaling, Margins
from pyhanko.sign import signers
from pyhanko.sign.signers.pdf_signer import PdfSignatureMetadata, PdfSigner
from pyhanko.stamp import TextStampStyle

CERT_PATH = os.getenv("SIGNING_CERT_PATH", "certs/signing.cert.pem")
KEY_PATH  = os.getenv("SIGNING_KEY_PATH",  "certs/signing.key.pem")
KEY_PASS  = os.getenv("SIGNING_KEY_PASSPHRASE", "")


@lru_cache(maxsize=1)
def _load_signer() -> signers.SimpleSigner:
    passphrase = KEY_PASS.encode() if KEY_PASS else None
    return signers.SimpleSigner.load(KEY_PATH, CERT_PATH, key_passphrase=passphrase)


_INVISIBLE_STAMP = TextStampStyle(stamp_text="", border_width=0)


def _build_stamp_style(signature_image_b64: str) -> TextStampStyle:
    """Renders the drawn signature image at full opacity with no margins or background."""
    img_bytes = base64.b64decode(signature_image_b64)
    # Keep RGBA so the transparent canvas background stays transparent in the PDF
    pil_img   = Image.open(io.BytesIO(img_bytes)).convert("RGBA")
    pdf_image = PdfImage(pil_img, opacity=1.0)

    return TextStampStyle(
        background=pdf_image,
        background_opacity=1.0,
        background_layout=SimpleBoxLayoutRule(
            x_align=AxisAlignment.ALIGN_MID,
            y_align=AxisAlignment.ALIGN_MID,
            margins=Margins(left=0, right=0, top=0, bottom=0),
            inner_content_scaling=InnerScaling.STRETCH_TO_FIT,
        ),
        stamp_text="",
        border_width=0,
    )


def sign_pdf(
    pdf_bytes: bytes,
    field_name: str,
    signer_name: str,
    signer_email: str,
    reason: str,
    location: Optional[str],
    signature_image_b64: Optional[str] = None,
) -> bytes:
    """
    Applies a PAdES signature to an existing signature field.
    If signature_image_b64 is provided, the drawn signature is rendered visually
    inside the field; otherwise an invisible cryptographic signature is applied.
    """
    writer = IncrementalPdfFileWriter(io.BytesIO(pdf_bytes))

    meta = PdfSignatureMetadata(
        field_name=field_name,
        name=signer_name,
        reason=reason,
        location=location or None,
        certify=False,
    )

    stamp_style = _build_stamp_style(signature_image_b64) if signature_image_b64 else _INVISIBLE_STAMP
    pdf_signer  = PdfSigner(meta, signer=_load_signer(), stamp_style=stamp_style)
    result      = pdf_signer.sign_pdf(writer)

    result.seek(0)
    return result.read()
