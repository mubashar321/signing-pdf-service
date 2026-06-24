import os
from typing import Optional
from fastapi import Header, HTTPException

_API_KEY = os.getenv("API_KEY", "")


def require_api_key(x_api_key: Optional[str] = Header(default=None, alias="X-Api-Key")) -> None:
    if _API_KEY and x_api_key != _API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
