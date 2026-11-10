"""프로필 API: 목록 보기, 만들기. 비밀번호 없는 프로필이다."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import connect

router = APIRouter(prefix="/api/profiles")


class NewProfile(BaseModel):
    name: str


@router.get("")
def list_profiles():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT id, name FROM profile ORDER BY id")]


@router.post("")
def create_profile(body: NewProfile):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "프로필 이름을 입력해 주세요.")
    with connect() as conn:
        if conn.execute("SELECT 1 FROM profile WHERE name = ?", (name,)).fetchone():
            raise HTTPException(409, "같은 이름의 프로필이 이미 있어요. 다른 이름을 입력해 주세요.")
        cur = conn.execute("INSERT INTO profile (name) VALUES (?)", (name,))
        conn.commit()
        return {"id": cur.lastrowid, "name": name}
