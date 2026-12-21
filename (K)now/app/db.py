"""SQLite 연결과 테이블 생성.

모든 사용자 데이터 테이블에 profile_id를 둔다.
나중에 로그인을 붙여도 테이블 구조를 바꾸지 않기 위해서다.
카테고리와 태그는 코드가 아니라 테이블(데이터)로 관리한다.
"""
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "know.db"
SEED_TAGS = ROOT / "data" / "seed_tags.json"
SEED_INGREDIENTS = ROOT / "data" / "seed_ingredients.json"
NAME_HINTS = ROOT / "data" / "name_hints.json"
HERO_KEYWORDS = NAME_HINTS.parent / "hero_keywords.json"  # 제품명의 핵심 성분 낱말(판정 규칙 hero)

SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS category (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS tag (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('효능', '특성'))
);
CREATE TABLE IF NOT EXISTS ingredient (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name_ko TEXT NOT NULL,
    name_en TEXT,
    source TEXT,
    is_uncertain INTEGER NOT NULL DEFAULT 0,   -- 내가(Claude) 분류에 확신이 없는 항목
    is_preservative INTEGER NOT NULL DEFAULT 0, -- 1% 기준선을 긋는 보존 기능 성분
    confirmed INTEGER NOT NULL DEFAULT 0,      -- 사용자가 화면에서 확인함
    review_note TEXT                           -- 사용자가 남긴 수정 의견
);
CREATE TABLE IF NOT EXISTS ingredient_alias (
    ingredient_id INTEGER NOT NULL REFERENCES ingredient(id),
    alias TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ingredient_tag (
    ingredient_id INTEGER NOT NULL REFERENCES ingredient(id),
    tag_id INTEGER NOT NULL REFERENCES tag(id),
    PRIMARY KEY (ingredient_id, tag_id)
);
CREATE TABLE IF NOT EXISTS product (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profile(id),
    category_id INTEGER NOT NULL REFERENCES category(id),
    name TEXT NOT NULL,
    brand TEXT,
    price INTEGER,
    volume TEXT,
    opened_on TEXT,
    expires_on TEXT,
    season_use TEXT NOT NULL DEFAULT 'all' CHECK (season_use IN ('dry', 'oily', 'all')),  -- 옛 칸. skin_use로 바뀜(안 씀)
    raw_ingredients TEXT NOT NULL DEFAULT '',
    remaining_pct INTEGER,      -- 남은 양(0~100). NULL이면 직접 조절한 적 없음 -> 개봉일·사용 기한으로 추정
    remaining_set_on TEXT,      -- 남은 양을 마지막으로 조절한 날짜
    pao_months INTEGER,
    -- 쓰는 시기(2026-11-23 네 가지로 나눔). 값과 화면 이름은 app/routes/products.py
    skin_use TEXT,              -- 피부 상태: very_dry / dry / all / oily
    season TEXT,                -- 계절: winter / transition / summer / all
    time_of_day TEXT,           -- 하루 중: am / pm / both
    situations TEXT,            -- 상황(쉼표로 여러 개): 예민할 때, 각질 정리할 때, 트러블 날 때         -- 개봉 후 사용기간(개월). 개봉일 + 이 기간과 사용 기한 중 이른 날까지 쓴다
    container TEXT,             -- 병 그림 모양. 크림만 '단지'/'튜브' 중 고름. NULL이면 카테고리 기본 모양
    created_on TEXT             -- 선반에 올린 날(미개봉 제품의 '잠자는 자산' 판단에 쓴다)
);
CREATE TABLE IF NOT EXISTS product_ingredient (
    product_id INTEGER NOT NULL REFERENCES product(id),
    position INTEGER NOT NULL,
    raw_name TEXT NOT NULL,
    ingredient_id INTEGER REFERENCES ingredient(id),  -- NULL이면 사전에 없는 '미분류'
    below_1pct INTEGER NOT NULL DEFAULT 0             -- 첫 보존제 뒤 성분: 1% 이하로 추정
);
CREATE TABLE IF NOT EXISTS product_concentration (
    product_id INTEGER NOT NULL REFERENCES product(id),
    ingredient_id INTEGER NOT NULL REFERENCES ingredient(id),
    percent REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS skin_record (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profile(id),
    recorded_on TEXT NOT NULL,
    skin_type TEXT NOT NULL CHECK (skin_type IN ('건성', '복합성', '지성'))
);
-- 확인하기 기록. 판정 근거(겹친 성분, 각 점수)를 detail_json에 함께 저장한다.
CREATE TABLE IF NOT EXISTS check_result (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profile(id),
    checked_on TEXT NOT NULL,
    product_name TEXT NOT NULL,
    category_id INTEGER REFERENCES category(id),
    price INTEGER,
    raw_ingredients TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('No', 'Know', 'Now')),
    similarity REAL,                                   -- 가장 비슷한 보유 제품과의 유사도(0~1)
    closest_product_id INTEGER REFERENCES product(id),
    detail_json TEXT NOT NULL DEFAULT '{}',
    decision TEXT CHECK (decision IN ('안 사기로 함', '샀어요')),  -- 아직 안 골랐으면 NULL
    revisit_on TEXT                                    -- '안 사기로 함'일 때 다시 볼 날짜
);
-- 장부: 들임(구매), 비움(다 씀), 참음(확인 후 안 삼)이 날짜순으로 쌓인다.
CREATE TABLE IF NOT EXISTS ledger_entry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profile(id),
    entry_on TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('들임', '비움', '참음')),
    product_name TEXT NOT NULL,
    amount INTEGER NOT NULL DEFAULT 0,
    product_id INTEGER REFERENCES product(id),
    check_id INTEGER REFERENCES check_result(id)
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# 이미 만들어진 know.db에 나중에 추가한 칸. CREATE TABLE IF NOT EXISTS는 기존 테이블에 칸을 더하지 않으므로
# 없는 칸만 ALTER TABLE로 붙인다.
ADDED_COLUMNS = [
    ("ingredient", "is_preservative", "INTEGER NOT NULL DEFAULT 0"),
    ("ingredient", "confirmed", "INTEGER NOT NULL DEFAULT 0"),
    ("ingredient", "review_note", "TEXT"),
    ("product", "remaining_pct", "INTEGER"),
    ("product", "remaining_set_on", "TEXT"),
    ("product", "container", "TEXT"),
    ("product", "pao_months", "INTEGER"),
    ("product", "skin_use", "TEXT"),
    ("product", "season", "TEXT"),
    ("product", "time_of_day", "TEXT"),
    ("product", "situations", "TEXT"),
    ("product", "avoid", "TEXT"),  # 피할 때(쉼표로 여러 개): 지금은 '예민할 때'만
    ("product", "created_on", "TEXT"),
    ("check_result", "volume", "TEXT"),  # 사려는 제품의 용량(예: 50ml). '샀어요'면 제품에 그대로 옮긴다
    ("check_result", "brand", "TEXT"),
    ("ingredient", "role", "TEXT"),  # 성분이 하는 일 한 줄(제품 상세·확인 결과의 대표 성분에 보여준다)
    ("check_result", "thinking", "INTEGER NOT NULL DEFAULT 0"),  # '고민해 볼게요'를 누름(결정 전, 장부에 안 남김)
    ("check_result", "container", "TEXT"),  # 사려는 크림의 용기(단지/튜브). '샀어요'면 제품으로 옮긴다
    ("product_ingredient", "below_1pct", "INTEGER NOT NULL DEFAULT 0"),
    # 사용자가 누른 '내세우는 효능' 버튼(쉼표로 이음, 시험 중인 B 방식). '샀어요'면 확인 기록에서 제품으로 옮긴다
    ("product", "claimed_effects", "TEXT"),
    # 지금 피부 상태와 정도(JSON). 예: {"따갑고 건조함": "보통"}. 없으면 빈 칸
    ("skin_record", "conditions", "TEXT"),
    ("check_result", "claimed_effects", "TEXT"),
]


def _add_missing_columns(conn: sqlite3.Connection) -> None:
    for table, col, ddl in ADDED_COLUMNS:
        cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")]
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init_db() -> None:
    """테이블을 만들고, 카테고리·태그·성분 사전 시드를 넣는다."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        _add_missing_columns(conn)
        # 옛 '쓰는 시기'(season_use)를 새 칸으로 옮긴다. 이미 옮긴 제품은 건드리지 않는다.
        conn.execute("UPDATE product SET skin_use = season_use, season = 'all', time_of_day = 'both', situations = ''"
                     " WHERE skin_use IS NULL")
        # 선반에 올린 날을 모르는 옛 제품은 오늘 올린 것으로 본다(잠자는 자산이 바로 되지 않게).
        conn.execute("UPDATE product SET created_on = date('now', 'localtime') WHERE created_on IS NULL")
        conn.execute("DROP TABLE IF EXISTS saved_money")  # 장부(ledger_entry)의 '참음'으로 대체됨
        seed = json.loads(SEED_TAGS.read_text(encoding="utf-8"))
        for name in seed["categories"]:
            conn.execute("INSERT OR IGNORE INTO category (name) VALUES (?)", (name,))
        for tag in seed["tags"]:
            conn.execute(
                "INSERT OR IGNORE INTO tag (name, kind) VALUES (?, ?)",
                (tag["name"], tag["kind"]),
            )
        # 시드에서 빠진 태그는 지운다(2026-12-15: '보습'과 '장벽'을 '보습·장벽' 하나로 합침)
        names = [t["name"] for t in seed["tags"]]
        old = f"SELECT id FROM tag WHERE name NOT IN ({','.join('?' * len(names))})"
        conn.execute(f"DELETE FROM ingredient_tag WHERE tag_id IN ({old})", names)
        conn.execute(f"DELETE FROM tag WHERE id IN ({old})", names)
        # 눌러 둔 '내세우는 효능' 버튼 값도 옮긴다(보습, 장벽 -> 보습·장벽). 이미 옮긴 값은 그대로.
        merged = {"보습": "보습·장벽", "장벽": "보습·장벽"}
        for table in ("product", "check_result"):
            for r in conn.execute(f"SELECT id, claimed_effects FROM {table} WHERE claimed_effects != ''").fetchall():
                new = []
                for e in r["claimed_effects"].split(","):
                    e = merged.get(e, e)
                    if e not in new:
                        new.append(e)
                if ",".join(new) != r["claimed_effects"]:
                    conn.execute(f"UPDATE {table} SET claimed_effects = ? WHERE id = ?", (",".join(new), r["id"]))
        seed_ingredients(conn)
        refresh_products(conn)
        backfill_ledger(conn)
        backfill_avoid(conn)


def backfill_avoid(conn: sqlite3.Connection) -> None:
    """'피할 때' 칸을 만들기 전에 올린 제품(avoid가 비어 있음)은 전성분으로 추천한 값을 한 번 채운다."""
    from app.core import overlap

    tags = load_tags(conn)
    for p in conn.execute("SELECT id, situations FROM product WHERE avoid IS NULL").fetchall():
        items = [dict(x) for x in conn.execute(
            "SELECT position, raw_name, ingredient_id, below_1pct FROM product_ingredient WHERE product_id = ?", (p["id"],))]
        avoid = overlap.recommend_avoid(items, tags)
        situations = [x for x in (p["situations"] or "").split(",") if x and x not in avoid]
        conn.execute("UPDATE product SET avoid = ?, situations = ? WHERE id = ?", (",".join(avoid), ",".join(situations), p["id"]))


def backfill_ledger(conn: sqlite3.Connection) -> None:
    """장부에 '들임'이 없는 제품(장부를 만들기 전에 올린 제품, 옛 파일에서 가져온 제품)은
    선반에 올린 날로 '들임'을 한 번 채워 넣는다. 이미 있으면 건드리지 않는다."""
    conn.execute(
        "INSERT INTO ledger_entry (profile_id, entry_on, kind, product_name, amount, product_id)"
        " SELECT p.profile_id, COALESCE(p.created_on, date('now', 'localtime')), '들임', p.name, COALESCE(p.price, 0), p.id FROM product p"
        " WHERE NOT EXISTS (SELECT 1 FROM ledger_entry l WHERE l.product_id = p.id AND l.kind = '들임')")


def seed_ingredients(conn: sqlite3.Connection) -> None:
    """성분 사전 시드를 넣는다. 한글명이 같은 성분은 새로 만들지 않고 내용을 갱신한다.

    사용자가 화면에서 남긴 확인 표시(confirmed)와 메모(review_note)는 건드리지 않는다.
    """
    seed = json.loads(SEED_INGREDIENTS.read_text(encoding="utf-8"))
    tag_ids = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM tag")}
    for e in seed["ingredients"]:
        source = seed["sources"][e["src"]]
        values = (e.get("en"), source, int(e.get("unsure", False)), int(e.get("pres", False)), e.get("role"))
        row = conn.execute("SELECT id FROM ingredient WHERE name_ko = ?", (e["ko"],)).fetchone()
        if row:
            ing_id = row["id"]
            conn.execute("UPDATE ingredient SET name_en=?, source=?, is_uncertain=?, is_preservative=?, role=? WHERE id=?",
                         (*values, ing_id))
        else:
            ing_id = conn.execute(
                "INSERT INTO ingredient (name_ko, name_en, source, is_uncertain, is_preservative, role) VALUES (?,?,?,?,?,?)",
                (e["ko"], *values)).lastrowid
        # 별칭과 태그는 시드 내용으로 다시 채운다.
        conn.execute("DELETE FROM ingredient_alias WHERE ingredient_id = ?", (ing_id,))
        conn.execute("DELETE FROM ingredient_tag WHERE ingredient_id = ?", (ing_id,))
        for alias in e.get("aka", []):
            conn.execute("INSERT INTO ingredient_alias (ingredient_id, alias) VALUES (?, ?)", (ing_id, alias))
        for tag in e["tags"]:
            conn.execute("INSERT INTO ingredient_tag (ingredient_id, tag_id) VALUES (?, ?)", (ing_id, tag_ids[tag]))


def load_lookup(conn: sqlite3.Connection) -> tuple[dict[str, int], set[int]]:
    """DB의 사전으로 찾기 표와 보존제 id 집합을 만든다(app/core/dictionary.py에 넘길 재료)."""
    from app.core.dictionary import build_lookup

    names: dict[int, list[str]] = {}
    for r in conn.execute("SELECT id, name_ko, name_en FROM ingredient"):
        names[r["id"]] = [r["name_ko"]] + ([r["name_en"]] if r["name_en"] else [])
    for r in conn.execute("SELECT ingredient_id, alias FROM ingredient_alias"):
        names[r["ingredient_id"]].append(r["alias"])
    preservatives = {r["id"] for r in conn.execute("SELECT id FROM ingredient WHERE is_preservative = 1")}
    return build_lookup(list(names.items())), preservatives


def load_roles(conn: sqlite3.Connection) -> dict[int, str]:
    """성분 id -> 하는 일 한 줄(대표 성분 설명)."""
    return {r["id"]: r["role"] for r in conn.execute("SELECT id, role FROM ingredient WHERE role IS NOT NULL")}


def load_tags(conn: sqlite3.Connection) -> dict[int, dict[str, list[str]]]:
    """성분 id -> {"효능": [...], "특성": [...]} 표(app/core/overlap.py에 넘길 재료)."""
    tags: dict[int, dict[str, list[str]]] = {}
    for r in conn.execute("SELECT it.ingredient_id, t.name, t.kind FROM ingredient_tag it"
                          " JOIN tag t ON t.id = it.tag_id ORDER BY t.id"):
        tags.setdefault(r["ingredient_id"], {"효능": [], "특성": []})[r["kind"]].append(r["name"])
    # 주력 효능 규칙에 쓰는 표시(app/core/config.py): "고시" = 기능성 고시 성분의 효능, "바탕" = 바탕 성분(글라이콜류)
    from app.core import config
    for r in conn.execute("SELECT id, name_ko, source FROM ingredient"):
        claimed = config.CLAIMED_SOURCES.get(r["source"])
        if claimed:
            tags.setdefault(r["id"], {"효능": [], "특성": []})["고시"] = claimed
        if r["name_ko"] in config.BASE_INGREDIENTS:
            tags.setdefault(r["id"], {"효능": [], "특성": []})["바탕"] = True
        if r["name_ko"] in config.PM_ANYWHERE:   # 레티노이드: 조금만 있어도 주름 제품(product_main_effect)
            tags.setdefault(r["id"], {"효능": [], "특성": []})["레티노이드"] = True
        if r["name_ko"] in config.MULTI_ROLE:   # 여러 일을 하는 성분: 이 효능 제품에서만 대표 성분
            tags.setdefault(r["id"], {"효능": [], "특성": []})["여러일"] = config.MULTI_ROLE[r["name_ko"]]
        if r["name_ko"] in config.KEY_COMMON:   # guide 판정의 대표 성분에서 빼는 흔한 성분
            tags.setdefault(r["id"], {"효능": [], "특성": []})["흔함"] = True
    return tags


def load_name_hints() -> dict[str, list[str]]:
    """효능 -> 제품명 단서 단어 목록(data/name_hints.json). 예: {"주름": ["퍼밍", "링클", ...]}"""
    return json.loads(NAME_HINTS.read_text(encoding="utf-8"))["hints"]


def load_hero_keywords() -> dict[str, list[str]]:
    """핵심 성분 -> 제품명에 적히는 낱말(data/hero_keywords.json). 예: {"PDRN": ["pdrn", "피디알엔"]}"""
    return json.loads(HERO_KEYWORDS.read_text(encoding="utf-8"))


def latest_skin(conn: sqlite3.Connection, profile_id: int):
    """가장 최근 피부 기록(모든 분석의 기준). 없으면 None."""
    return conn.execute("SELECT recorded_on, skin_type, conditions FROM skin_record WHERE profile_id = ?"
                        " ORDER BY recorded_on DESC, id DESC LIMIT 1", (profile_id,)).fetchone()


def refresh_products(conn: sqlite3.Connection) -> None:
    """모든 제품의 전성분을 지금 사전과 규칙으로 다시 읽는다(서버를 켤 때마다).

    사전에 성분을 더하거나 1% 기준선 규칙을 바꾸면 이미 올린 제품에도 바로 반영되게 하기 위해서다.
    """
    from app.core.dictionary import analyze

    lookup, preservatives = load_lookup(conn)
    for p in conn.execute("SELECT id, raw_ingredients FROM product").fetchall():
        items = analyze(p["raw_ingredients"], lookup, preservatives)
        conn.execute("DELETE FROM product_ingredient WHERE product_id = ?", (p["id"],))
        conn.executemany(
            "INSERT INTO product_ingredient (product_id, position, raw_name, ingredient_id, below_1pct) VALUES (?,?,?,?,?)",
            [(p["id"], it["position"], it["raw_name"], it["ingredient_id"], int(it["below_1pct"])) for it in items])
