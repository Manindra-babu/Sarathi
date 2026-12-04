import json

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.config import get_settings
from core.security import create_access_token, hash_password, verify_password
from db.models import Profile, User, new_uuid
from db.session import get_db
from routers.deps import COOKIE_NAME, get_current_user

router = APIRouter(tags=["auth"])


class RegisterBody(BaseModel):
    email: str
    password: str
    display_name: str | None = None


class LoginBody(BaseModel):
    email: str
    password: str


class ProfileBody(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    resume_url: str | None = None
    location_lat: float | None = None
    location_lng: float | None = None
    location_label: str | None = None
    skills: list[str] | None = None
    links: dict[str, str] | None = None


def _set_auth_cookie(response: Response, user_id: str) -> None:
    settings = get_settings()
    token = create_access_token(user_id)
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.ENV == "prod",
        max_age=7 * 24 * 3600,
        path="/",
    )


@router.post("/auth/register")
def register(body: RegisterBody, response: Response, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == body.email.lower()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    user = User(
        id=new_uuid(),
        email=body.email.lower(),
        display_name=body.display_name or body.email.split("@")[0],
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.add(Profile(user_id=user.id, full_name=user.display_name))
    db.commit()
    _set_auth_cookie(response, user.id)
    return {"id": user.id, "email": user.email, "display_name": user.display_name}


@router.post("/auth/login")
def login(body: LoginBody, response: Response, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    _set_auth_cookie(response, user.id)
    return {"id": user.id, "email": user.email, "display_name": user.display_name}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "timezone": user.timezone,
    }


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = db.query(Profile).filter(Profile.user_id == user.id).first()
    if not prof:
        return {"user_id": user.id, "skills": [], "links": {}}
    return {
        "user_id": prof.user_id,
        "full_name": prof.full_name,
        "phone": prof.phone,
        "resume_url": prof.resume_url,
        "location_lat": prof.location_lat,
        "location_lng": prof.location_lng,
        "location_label": prof.location_label,
        "skills": json.loads(prof.skills_json) if prof.skills_json else [],
        "links": json.loads(prof.links_json) if prof.links_json else {},
    }


@router.put("/profile")
async def update_profile(body: ProfileBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prof = db.query(Profile).filter(Profile.user_id == user.id).first()
    if not prof:
        prof = Profile(user_id=user.id)
        db.add(prof)
    prof.full_name = body.full_name
    prof.phone = body.phone
    prof.resume_url = body.resume_url
    label_changed = body.location_label != prof.location_label
    prof.location_label = body.location_label
    if label_changed and body.location_lat is None and body.location_lng is None:
        prof.location_lat = None
        prof.location_lng = None
        if body.location_label and body.location_label.strip():
            try:
                from integrations.nominatim import geocode_place

                geo = await geocode_place(body.location_label.strip(), limit=1)
                if geo:
                    prof.location_lat = geo[0]["lat"]
                    prof.location_lng = geo[0]["lng"]
            except Exception:
                pass
    else:
        prof.location_lat = body.location_lat
        prof.location_lng = body.location_lng
    if body.skills is not None:
        prof.skills_json = json.dumps(body.skills)
    if body.links is not None:
        prof.links_json = json.dumps(body.links)
    db.commit()
    return {"ok": True, "location_lat": prof.location_lat, "location_lng": prof.location_lng}
