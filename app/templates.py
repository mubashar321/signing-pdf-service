import json
import os
import shutil

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from .auth import require_api_key
from .database import STORAGE_PATH, get_db
from .models import Template
from .schemas import FieldDef, TemplateOut

router = APIRouter(prefix="/templates", tags=["Templates"], dependencies=[Depends(require_api_key)])


def _template_dir(template_id: int) -> str:
    path = os.path.join(STORAGE_PATH, "templates", str(template_id))
    os.makedirs(path, exist_ok=True)
    return path


def _get_or_404(template_id: int, db: Session) -> Template:
    t = db.get(Template, template_id)
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")
    return t


@router.get("", response_model=list[TemplateOut])
def list_templates(db: Session = Depends(get_db)):
    return db.query(Template).order_by(Template.id).all()


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(template_id: int, db: Session = Depends(get_db)):
    return _get_or_404(template_id, db)


@router.post("", response_model=TemplateOut, status_code=201)
async def create_template(
    name:        str        = Form(...),
    description: str        = Form(default=""),
    fields:      str        = Form(..., description="JSON array of FieldDef"),
    pdf:         UploadFile = File(...),
    db:          Session    = Depends(get_db),
):
    try:
        field_defs = [FieldDef(**f) for f in json.loads(fields)]
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Invalid fields JSON: {e}")

    # Persist to DB first to get an ID, then save file
    template = Template(
        name=name,
        description=description,
        fields=[f.model_dump(mode="json") for f in field_defs],
        pdf_path="",
    )
    db.add(template)
    db.flush()  # get ID without committing

    pdf_path = os.path.join(_template_dir(template.id), "template.pdf")
    with open(pdf_path, "wb") as fh:
        shutil.copyfileobj(pdf.file, fh)

    template.pdf_path = pdf_path
    db.commit()
    db.refresh(template)
    return template


@router.put("/{template_id}", response_model=TemplateOut)
async def update_template(
    template_id: int,
    name:        str             = Form(None),
    description: str             = Form(None),
    fields:      str             = Form(None, description="JSON array of FieldDef"),
    pdf:         UploadFile      = File(None),
    db:          Session         = Depends(get_db),
):
    """Update template metadata and/or replace the PDF (e.g. new BAA version)."""
    template = _get_or_404(template_id, db)

    if name is not None:
        template.name = name
    if description is not None:
        template.description = description
    if fields is not None:
        try:
            field_defs = [FieldDef(**f) for f in json.loads(fields)]
            template.fields = [f.model_dump(mode="json") for f in field_defs]
        except Exception as e:
            raise HTTPException(status_code=422, detail=f"Invalid fields JSON: {e}")
    if pdf is not None:
        pdf_path = os.path.join(_template_dir(template_id), "template.pdf")
        with open(pdf_path, "wb") as fh:
            shutil.copyfileobj(pdf.file, fh)
        template.pdf_path = pdf_path

    db.commit()
    db.refresh(template)
    return template


@router.delete("/{template_id}", status_code=204)
def delete_template(template_id: int, db: Session = Depends(get_db)):
    template = _get_or_404(template_id, db)
    db.delete(template)
    db.commit()
