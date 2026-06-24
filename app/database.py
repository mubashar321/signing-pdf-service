import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

STORAGE_PATH = os.getenv("STORAGE_PATH", "storage")
DB_PATH = os.path.join(STORAGE_PATH, "db.sqlite3")
os.makedirs(STORAGE_PATH, exist_ok=True)

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
