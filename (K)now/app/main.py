from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.db import connect, init_db
from app.routes import ingredients, products, profiles

STATIC = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="(K)now", lifespan=lifespan)
app.include_router(profiles.router)
app.include_router(ingredients.router)
app.include_router(products.router)


@app.get("/api/health")
def health():
    """DB가 열리고 시드가 들어갔는지 확인한다."""
    with connect() as conn:
        categories = [r["name"] for r in conn.execute("SELECT name FROM category")]
        tags = conn.execute("SELECT COUNT(*) AS n FROM tag").fetchone()["n"]
    return {"ok": True, "categories": categories, "tag_count": tags}


# 정적 파일은 맨 마지막에 마운트해야 /api 경로를 가리지 않는다.
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
