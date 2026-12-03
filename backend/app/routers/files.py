"""Signed media delivery with HTTP Range support (needed for video seeking)."""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import MediaAsset
from ..security import verify_file_sig
from ..storage import get_storage

router = APIRouter(prefix="/api/files", tags=["files"])


@router.get("/{asset_id}")
def get_file(asset_id: str, exp: int, sig: str, request: Request, d: str = "i", db: Session = Depends(get_db)):
    disposition = "attachment" if d == "a" else "inline"
    if not verify_file_sig(asset_id, exp, disposition, sig):
        raise HTTPException(403, "Link expired or invalid")
    a = db.get(MediaAsset, asset_id)
    if not a:
        raise HTTPException(404, "File not found")
    st = get_storage()
    presigned = st.presigned_get(a.storage_key, a.filename, disposition, a.content_type)
    if presigned:
        return RedirectResponse(presigned, status_code=307)
    try:
        size = st.size(a.storage_key)
    except FileNotFoundError:
        raise HTTPException(404, "File missing from storage")
    safe_name = a.filename.replace('"', "")
    headers = {"Accept-Ranges": "bytes", "Content-Disposition": f'{disposition}; filename="{safe_name}"',
               "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"}
    rng = request.headers.get("range")
    if rng and rng.startswith("bytes="):
        start_s, _, end_s = rng[6:].split(",")[0].partition("-")
        try:
            if start_s:
                start = int(start_s)
                end = int(end_s) if end_s else size - 1
            else:
                start, end = max(0, size - int(end_s)), size - 1
        except ValueError:
            raise HTTPException(416, "Bad range")
        end = min(end, size - 1)
        if start > end or start >= size:
            raise HTTPException(416, "Range not satisfiable", headers={"Content-Range": f"bytes */{size}"})
        headers.update({"Content-Range": f"bytes {start}-{end}/{size}", "Content-Length": str(end - start + 1)})
        return StreamingResponse(st.open_range(a.storage_key, start, end), status_code=206, media_type=a.content_type, headers=headers)
    headers["Content-Length"] = str(size)
    return StreamingResponse(st.open_range(a.storage_key, 0, size - 1), media_type=a.content_type, headers=headers)
