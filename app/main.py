import json
import logging
import os

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

load_dotenv()

from .auth import require_api_key
from .database import Base, engine
from .flattener import flatten_values
from .preparer import embed_signature_fields
from .schemas import SignatureFieldDef
from .signer import sign_pdf
from .templates import router as templates_router
from .submissions import router as submissions_router
from .baa import router as baa_router

# Create DB tables on startup
Base.metadata.create_all(bind=engine)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="PDF Signing Service", docs_url=None, redoc_url=None)
app.include_router(templates_router)
app.include_router(submissions_router)
app.include_router(baa_router)

# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok"}


# ── Prepare — embed blank signature field placeholders ───────────────────────

@app.post("/prepare")
async def prepare(
    pdf: UploadFile = File(...),
    fields: str = Form(..., description="JSON array of SignatureFieldDef objects"),
    _: None = Depends(require_api_key),
):
    """
    Step 1 of the signing workflow.
    Embeds AcroForm signature placeholders at the given coordinates so each
    signer's field is pre-positioned in the document before anyone signs.
    """
    pdf_bytes = await pdf.read()

    try:
        raw = json.loads(fields)
        field_defs = [SignatureFieldDef(**f) for f in raw]
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Invalid fields JSON: {e}")

    try:
        signed = embed_signature_fields(pdf_bytes, field_defs)
    except Exception as e:
        logger.exception("Failed to embed signature fields")
        raise HTTPException(status_code=500, detail=str(e))

    return Response(content=signed, media_type="application/pdf")


# ── Flatten — draw filled data-field values onto the page ────────────────────

@app.post("/flatten")
async def flatten(
    pdf: UploadFile = File(...),
    overlays: str = Form(..., description="JSON array of {page,x,y,width,height,type,value}"),
    _: None = Depends(require_api_key),
):
    """
    Renders filled data-field values (text/date/number/checkbox/radio/select)
    onto the PDF. Must be applied BEFORE any signature (it rewrites the file).
    """
    pdf_bytes = await pdf.read()
    try:
        items = json.loads(overlays)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Invalid overlays JSON: {e}")

    try:
        out = flatten_values(pdf_bytes, items)
    except Exception as e:
        logger.exception("Failed to flatten data fields")
        raise HTTPException(status_code=500, detail=str(e))

    return Response(content=out, media_type="application/pdf")


# ── Sign — apply cryptographic signature to one field ────────────────────────

@app.post("/sign")
async def sign(
    pdf: UploadFile = File(...),
    field_name: str = Form(...),
    signer_name: str = Form(...),
    signer_email: str = Form(...),
    reason: str = Form(default="I agree to the terms of this document"),
    location: str = Form(default=""),
    signature_image_b64: str = Form(default=""),
    _: None = Depends(require_api_key),
):
    """
    Step 2 (repeated per signer) of the signing workflow.
    Applies an incremental PAdES cryptographic signature to the named field.
    Existing signatures on prior fields are preserved intact.
    If signature_image_b64 (base64 PNG) is provided, it is rendered visually
    inside the field; otherwise the signature is cryptographic-only.
    """
    pdf_bytes = await pdf.read()

    try:
        # pyHanko's sign_pdf calls asyncio.run() internally, which fails inside
        # this async endpoint's event loop — run it in a worker thread instead.
        signed = await run_in_threadpool(
            sign_pdf,
            pdf_bytes, field_name, signer_name, signer_email,
            reason, location or None,
            signature_image_b64=signature_image_b64 or None,
        )
    except Exception as e:
        logger.exception("Failed to sign PDF field '%s'", field_name)
        raise HTTPException(status_code=500, detail=str(e))

    return Response(content=signed, media_type="application/pdf")
