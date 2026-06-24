import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Body, Depends, HTTPException
from .auth import require_api_key
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .database import STORAGE_PATH, get_db
from .models import Signer, SignerStatus, Submission, SubmissionStatus, Template
from .preparer import embed_signature_fields
from .schemas import SignatureFieldDef, SignerIn, SignRequest, SubmissionOut
from .signer import sign_pdf

router = APIRouter(prefix="/submissions", tags=["Submissions"], dependencies=[Depends(require_api_key)])


def _get_or_404(submission_id: str, db: Session) -> Submission:
    s = db.get(Submission, submission_id)
    if not s:
        raise HTTPException(status_code=404, detail="Submission not found")
    return s


@router.post("", response_model=SubmissionOut, status_code=201)
def create_submission(
    template_id: int          = Body(...),
    signers:     list[SignerIn] = Body(...),
    db:          Session      = Depends(get_db),
):
    template = db.get(Template, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")

    # Prepare PDF — embed all signature fields from template
    with open(template.pdf_path, "rb") as fh:
        pdf_bytes = fh.read()

    field_defs = [SignatureFieldDef(**f) for f in template.fields]
    prepared = embed_signature_fields(pdf_bytes, field_defs)

    # Persist PDF
    sub_id  = str(uuid.uuid4())
    sub_dir = os.path.join(STORAGE_PATH, "submissions", sub_id)
    os.makedirs(sub_dir, exist_ok=True)
    pdf_path = os.path.join(sub_dir, "document.pdf")
    with open(pdf_path, "wb") as fh:
        fh.write(prepared)

    # DB records
    submission = Submission(id=sub_id, template_id=template_id, pdf_path=pdf_path)
    db.add(submission)
    for s in signers:
        db.add(Signer(submission_id=sub_id, **s.model_dump()))
    db.commit()
    db.refresh(submission)
    return submission


@router.get("/{submission_id}", response_model=SubmissionOut)
def get_submission(submission_id: str, db: Session = Depends(get_db)):
    return _get_or_404(submission_id, db)


@router.get("/{submission_id}/document")
def download_document(submission_id: str, db: Session = Depends(get_db)):
    submission = _get_or_404(submission_id, db)
    return FileResponse(
        submission.pdf_path,
        media_type="application/pdf",
        filename=f"submission_{submission_id}.pdf",
    )


@router.post("/{submission_id}/sign", response_model=SubmissionOut)
def sign_submission(
    submission_id: str,
    body:          SignRequest = Body(...),
    db:            Session     = Depends(get_db),
):
    submission = _get_or_404(submission_id, db)

    if submission.status == SubmissionStatus.completed:
        raise HTTPException(status_code=400, detail="Submission is already completed")

    # Find the signer by email
    signer = next((s for s in submission.signers if s.email == body.signer_email), None)
    if not signer:
        raise HTTPException(status_code=404, detail="Signer not found for this submission")

    if signer.status == SignerStatus.signed:
        raise HTTPException(status_code=400, detail="Signer has already signed")

    # Enforce order — all lower-order signers must have signed first
    pending_before = [
        s for s in submission.signers
        if s.order < signer.order and s.status == SignerStatus.pending
    ]
    if pending_before:
        names = ", ".join(s.name for s in pending_before)
        raise HTTPException(status_code=400, detail=f"Waiting for prior signers: {names}")

    # Apply signature incrementally to the current PDF
    with open(submission.pdf_path, "rb") as fh:
        pdf_bytes = fh.read()

    signed_bytes = sign_pdf(
        pdf_bytes,
        field_name=signer.field_name,
        signer_name=body.signer_name,
        signer_email=body.signer_email,
        reason=body.reason or "I agree to the terms of this document",
        location=body.location,
        signature_image_b64=body.signature_image_b64,
    )

    with open(submission.pdf_path, "wb") as fh:
        fh.write(signed_bytes)

    # Update signer
    signer.status    = SignerStatus.signed
    signer.signed_at = datetime.utcnow()

    # Mark submission complete if all signers are done
    if all(s.status == SignerStatus.signed for s in submission.signers):
        submission.status       = SubmissionStatus.completed
        submission.completed_at = datetime.utcnow()

    db.commit()
    db.refresh(submission)
    return submission
