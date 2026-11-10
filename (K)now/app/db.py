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
    is_uncertain INTEGER NOT NULL DEFAULT 0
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
    season_use TEXT NOT NULL DEFAULT 'all' CHECK (season_use IN ('dry', 'oily', 'all')),
    raw_ingredients TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS product_ingredient (
    product_id INTEGER NOT NULL REFERENCES product(id),
    position INTEGER NOT NULL,
    raw_name TEXT NOT NULL,
    ingredient_id INTEGER REFERENCES ingredient(id)  -- NULL이면 사전에 없는 '미분류'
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
CREATE TABLE IF NOT EXISTS saved_money (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL REFERENCES profile(id),
    checked_on TEXT NOT NULL,
    product_name TEXT NOT NULL,
    price INTEGER NOT NULL
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """테이블을 만들고, 비어 있으면 카테고리와 태그 시드를 넣는다."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        seed = json.loads(SEED_TAGS.read_text(encoding="utf-8"))
        for name in seed["categories"]:
            conn.execute("INSERT OR IGNORE INTO category (name) VALUES (?)", (name,))
        for tag in seed["tags"]:
            conn.execute(
                "INSERT OR IGNORE INTO tag (name, kind) VALUES (?, ?)",
                (tag["name"], tag["kind"]),
            )
