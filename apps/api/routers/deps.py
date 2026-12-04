from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from core.security import decode_access_token
from db.models import User
from db.session import get_db

COOKIE_NAME = "sarathi_session"


def get_current_user(
    sarathi_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not sarathi_session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    payload = decode_access_token(sarathi_session)
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session")
    user = db.query(User).filter(User.id == payload["sub"]).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user
