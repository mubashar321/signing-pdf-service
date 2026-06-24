import enum
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ── Field model ──────────────────────────────────────────────────────────────

class FieldType(str, enum.Enum):
    signature = "signature"
    initials  = "initials"
    text      = "text"
    date      = "date"
    number    = "number"
    checkbox  = "checkbox"
    radio     = "radio"
    select    = "select"
    image     = "image"


# Field types that the signer FILLS with a value that gets flattened onto the
# PDF, as opposed to cryptographic signature fields.
DATA_FIELD_TYPES = {
    FieldType.text, FieldType.date, FieldType.number,
    FieldType.checkbox, FieldType.radio, FieldType.select,
}
SIGNATURE_FIELD_TYPES = {FieldType.signature, FieldType.initials}


class PartyDef(BaseModel):
    """A signing role/party (DocuSeal calls these 'submitters')."""
    id:    str
    name:  str
    color: str = "#ef4444"
    order: int = 0


class FieldDef(BaseModel):
    """
    A single placeable field. Coordinates are fractions of the page so they are
    resolution-independent (matches preparer.py's percentage model).
    Back-compat: older callers that only set name/page/x/y/width/height get a
    `signature` field assigned to the first party.
    """
    id:          Optional[str] = None
    name:        str
    type:        FieldType     = FieldType.signature
    party:       Optional[str] = None          # PartyDef.id this field belongs to
    page:        int   = Field(ge=0,   description="0-indexed page number")
    x:           float = Field(ge=0.0, le=1.0, description="Left edge as fraction of page width")
    y:           float = Field(ge=0.0, le=1.0, description="Top edge as fraction of page height")
    width:       float = Field(gt=0.0, le=1.0, description="Width as fraction of page width")
    height:      float = Field(gt=0.0, le=1.0, description="Height as fraction of page height")
    required:    bool  = True
    default:     Optional[str]       = None
    placeholder: Optional[str]       = None
    options:     Optional[list[str]] = None     # for radio / select
    font_size:   Optional[float]     = None     # for flattened data fields


# Back-compat alias — existing imports of SignatureFieldDef keep working.
SignatureFieldDef = FieldDef


# ── Templates ─────────────────────────────────────────────────────────────────

class TemplateOut(BaseModel):
    id:          int
    name:        str
    description: str
    fields:      list[FieldDef]
    created_at:  datetime
    updated_at:  datetime

    class Config:
        from_attributes = True


# ── Submissions ───────────────────────────────────────────────────────────────

class SignerIn(BaseModel):
    name:       str
    email:      str
    field_name: str
    order:      int = 0


class SignerOut(BaseModel):
    id:         int
    name:       str
    email:      str
    field_name: str
    order:      int
    status:     str
    signed_at:  Optional[datetime]

    class Config:
        from_attributes = True


class SubmissionOut(BaseModel):
    id:           str
    template_id:  int
    status:       str
    signers:      list[SignerOut]
    created_at:   datetime
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True


class SignRequest(BaseModel):
    signer_email:        str
    signer_name:         str
    reason:              Optional[str] = "I agree to the terms of this document"
    location:            Optional[str] = None
    signature_image_b64: Optional[str] = None         # base64 PNG drawn by the user
    values:              Optional[dict[str, str]] = None   # {field_name: value} for data fields
