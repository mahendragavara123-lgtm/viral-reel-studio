from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import BrandStyle, MediaAsset, User
from ..schemas.api import BrandIn
from ..serializers import brand_out

router = APIRouter(prefix="/api/brand-styles", tags=["brand"])


def _check_assets(db: Session, user: User, body: BrandIn) -> None:
    c = body.config
    for aid, kinds in [(c.logo_asset_id, ("logo", "image")), (c.music_asset_id, ("music",))] + [(x, ("style_ref", "image", "video", "render")) for x in c.reference_asset_ids]:
        if aid:
            a = db.get(MediaAsset, aid)
            if not a or a.user_id != user.id or a.kind not in kinds:
                raise HTTPException(422, "Referenced media not found in your library")


def _own(db, user, bid) -> BrandStyle:
    b = db.get(BrandStyle, bid)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Brand style not found")
    return b


def _set_default(db, user, b):
    if b.is_default:
        db.query(BrandStyle).filter(BrandStyle.user_id == user.id, BrandStyle.id != b.id).update({"is_default": False})


@router.get("")
def list_brands(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [brand_out(b, db) for b in db.query(BrandStyle).filter(BrandStyle.user_id == user.id).order_by(BrandStyle.created_at).all()]


@router.post("")
def create_brand(body: BrandIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if db.query(BrandStyle).filter(BrandStyle.user_id == user.id).count() >= 30:
        raise HTTPException(400, "Maximum of 30 brand styles")
    _check_assets(db, user, body)
    b = BrandStyle(user_id=user.id, name=body.name.strip(), is_default=body.is_default, config=body.config.model_dump())
    db.add(b)
    db.flush()
    _set_default(db, user, b)
    db.commit()
    return brand_out(b, db)


@router.put("/{bid}")
def update_brand(bid: str, body: BrandIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    b = _own(db, user, bid)
    _check_assets(db, user, body)
    b.name, b.is_default, b.config = body.name.strip(), body.is_default, body.config.model_dump()
    _set_default(db, user, b)
    db.commit()
    return brand_out(b, db)


@router.delete("/{bid}")
def delete_brand(bid: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_own(db, user, bid))
    db.commit()
    return {"ok": True}
