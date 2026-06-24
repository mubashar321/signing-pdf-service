import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .auth import require_api_key
from .baa_generator import generate_baa
from .database import STORAGE_PATH, get_db
from .models import Signer, SignerStatus, Submission, SubmissionStatus
from .preparer import embed_signature_fields
from .schemas import SignatureFieldDef

router = APIRouter(prefix="/baa", tags=["BAA"], dependencies=[Depends(require_api_key)])


class BaaRequest(BaseModel):
    owner_name:     str
    owner_title:    str
    owner_email:    str
    director_name:  str
    director_email: str
    agreement_date: str          # formatted date string e.g. "01/06/2026"
    tribeawl_email: str = "admin@tribeawl.com"
    tribeawl_name:  str = "TribeAWL Inc."


@router.post("/submission", status_code=201)
def create_baa_submission(body: BaaRequest, db: Session = Depends(get_db)):
    """
    Generates a professional BAA PDF with all party data embedded (names, titles, dates),
    embeds signature fields at the exact calculated positions, and creates a 3-party
    submission ready for signing.
    """
    # 1. Generate the BAA PDF with all text pre-filled
    pdf_bytes, field_positions = generate_baa(
        owner_name=body.owner_name,
        owner_title=body.owner_title,
        director_name=body.director_name,
        agreement_date=body.agreement_date,
        tribeawl_name=body.tribeawl_name,
    )

    # 2. Embed signature fields at the calculated positions
    field_defs = [SignatureFieldDef(**fp.to_dict()) for fp in field_positions]
    prepared   = embed_signature_fields(pdf_bytes, field_defs)

    # 3. Persist PDF
    sub_id  = str(uuid.uuid4())
    sub_dir = os.path.join(STORAGE_PATH, "submissions", sub_id)
    os.makedirs(sub_dir, exist_ok=True)
    pdf_path = os.path.join(sub_dir, "document.pdf")
    with open(pdf_path, "wb") as fh:
        fh.write(prepared)

    # 4. Create submission + signers (template_id=0 → custom generated)
    submission = Submission(id=sub_id, template_id=0, pdf_path=pdf_path)
    db.add(submission)

    signers_data = [
        {"name": body.tribeawl_name, "email": body.tribeawl_email, "field_name": "tribeawl_signature",         "order": 0},
        {"name": body.owner_name,    "email": body.owner_email,    "field_name": "covered_entity_signature",   "order": 1},
        {"name": body.director_name, "email": body.director_email, "field_name": "medical_director_signature", "order": 2},
    ]
    for s in signers_data:
        db.add(Signer(submission_id=sub_id, **s))

    db.commit()
    db.refresh(submission)

    return {
        "id":      sub_id,
        "status":  submission.status.value,
        "signers": [{"email": s["email"], "field_name": s["field_name"], "order": s["order"]} for s in signers_data],
    }
