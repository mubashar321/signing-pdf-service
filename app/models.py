import enum
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from .database import Base


class SubmissionStatus(str, enum.Enum):
    pending = "pending"
    completed = "completed"


class SignerStatus(str, enum.Enum):
    pending = "pending"
    signed = "signed"


class Template(Base):
    __tablename__ = "templates"

    id          = Column(Integer, primary_key=True)
    name        = Column(String, nullable=False)
    description = Column(Text, default="")
    pdf_path    = Column(String, nullable=False)
    fields      = Column(JSON, nullable=False)   # list of FieldDef dicts (each carries its own `party`)
    created_at  = Column(DateTime, default=datetime.utcnow)
    updated_at  = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    submissions = relationship("Submission", back_populates="template")


class Submission(Base):
    __tablename__ = "submissions"

    id          = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    template_id = Column(Integer, ForeignKey("templates.id"), nullable=False)
    pdf_path    = Column(String, nullable=False)
    status      = Column(Enum(SubmissionStatus), default=SubmissionStatus.pending)
    created_at  = Column(DateTime, default=datetime.utcnow)
    completed_at= Column(DateTime, nullable=True)

    template = relationship("Template", back_populates="submissions")
    signers  = relationship("Signer", back_populates="submission", order_by="Signer.order")


class Signer(Base):
    __tablename__ = "signers"

    id            = Column(Integer, primary_key=True)
    submission_id = Column(String, ForeignKey("submissions.id"), nullable=False)
    name          = Column(String, nullable=False)
    email         = Column(String, nullable=False)
    field_name    = Column(String, nullable=False)
    order         = Column(Integer, default=0)
    status        = Column(Enum(SignerStatus), default=SignerStatus.pending)
    signed_at     = Column(DateTime, nullable=True)

    submission = relationship("Submission", back_populates="signers")
