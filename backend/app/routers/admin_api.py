"""管理员个人 API 密钥和站内接口文档。"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import update
from sqlalchemy.orm import Session

from ..api_docs import render_markdown
from ..database import get_db
from ..deps import require_admin, require_session
from ..models import User
from ..security import api_key_digest, new_api_key

router = APIRouter(prefix="/admin-api", tags=["admin-api"], dependencies=[Depends(require_admin)])


class KeyStatus(BaseModel):
    enabled: bool
    suffix: str | None
    created_at: datetime | None


class IssuedKey(KeyStatus):
    key: str


def _status(user: User) -> KeyStatus:
    created = user.api_key_created_at
    return KeyStatus(enabled=bool(user.api_key_digest), suffix=user.api_key_suffix,
                     created_at=created.replace(tzinfo=timezone.utc) if created else None)


@router.get("/key", summary="查看当前账号的密钥状态")
def key_status(response: Response, user: User = Depends(require_session)) -> KeyStatus:
    response.headers["Cache-Control"] = "no-store"
    return _status(user)


@router.post("/key", summary="创建或重新生成密钥")
def issue_key(response: Response, replace: bool = False, user: User = Depends(require_session),
              db: Session = Depends(get_db)) -> IssuedKey:
    """每个账号只有一把密钥。已有密钥时传 replace=true，旧密钥立即失效。明文只返回一次。"""
    if user.api_key_digest and not replace:
        raise HTTPException(409, "已有密钥，请确认是否重新生成")
    key = new_api_key()
    created = datetime.now(timezone.utc)
    result = db.execute(update(User).where(
        User.id == user.id, User.session_id == user.session_id, User.role.in_(("admin", "owner")),
        User.api_key_digest == user.api_key_digest,
    ).values(api_key_digest=api_key_digest(key), api_key_suffix=key[-6:], api_key_created_at=created))
    if result.rowcount != 1:
        raise HTTPException(409, "账号或密钥已变更，请刷新后重试")
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return IssuedKey(enabled=True, suffix=key[-6:], created_at=created, key=key)


@router.delete("/key", summary="撤销当前账号的密钥")
def revoke_key(user: User = Depends(require_session), db: Session = Depends(get_db)) -> KeyStatus:
    user.revoke_api_key(db)
    db.commit()
    return _status(user)


@router.get("/docs", summary="获取完整接口文档")
def reference(request: Request) -> dict:
    return request.app.state.api_reference


@router.get("/docs.md", summary="下载 Markdown 文档", response_class=Response)
def download_reference(request: Request) -> Response:
    return Response(render_markdown(request.app.state.api_reference), media_type="text/markdown",
                    headers={"Content-Disposition": 'attachment; filename="mc-panel-api.md"'})
