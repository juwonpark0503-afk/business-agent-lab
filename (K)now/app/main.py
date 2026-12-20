from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.db import connect, init_db
from app.routes import agent_api, cart, catalog, golden, check, ingredients, ledger, products, profiles

STATIC = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="(K)now", lifespan=lifespan)
app.include_router(profiles.router)
app.include_router(ingredients.router)
app.include_router(products.router)
app.include_router(check.router)
app.include_router(ledger.router)
app.include_router(catalog.router)
app.include_router(golden.router)
app.include_router(cart.router)
app.include_router(agent_api.router)


@app.get("/api/health")
def health():
    """DB가 열리고 시드가 들어갔는지 확인한다."""
    with connect() as conn:
        categories = [r["name"] for r in conn.execute("SELECT name FROM category")]
        tags = conn.execute("SELECT COUNT(*) AS n FROM tag").fetchone()["n"]
    return {"ok": True, "categories": categories, "tag_count": tags}


@app.middleware("http")
async def no_stale_files(request, call_next):
    """화면 파일(html/js/css)을 브라우저가 옛 버전으로 계속 쓰지 않게, 매번 바뀌었는지 확인하게 한다.
    (바뀌지 않았으면 304로 짧게 끝나므로 느려지지 않는다.)"""
    response = await call_next(request)
    if not request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-cache"
    return response


# 정적 파일은 맨 마지막에 마운트해야 /api 경로를 가리지 않는다.
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
