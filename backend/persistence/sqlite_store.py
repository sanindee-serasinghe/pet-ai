"""Create the database if it is missing, then read and write rows.

Schema version 1 is the pet, the catalogue, the cupboard, and the event log.
Version 2 adds trait columns and a memory table. Each version runs once.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from backend.catalogue import CATALOGUE, DISLIKES, LIKES, STARTER_PACK, ItemDef
from backend.config import DEFAULT_PET_NAME
from backend.game_logic import (
    START_COINS,
    START_ENERGY,
    START_HAPPINESS,
    START_HUNGER,
    START_XP,
)
from backend.personality.traits import TRAITS

SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS pet (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL,
    xp INTEGER NOT NULL,
    coins INTEGER NOT NULL,
    hunger REAL NOT NULL,
    happiness REAL NOT NULL,
    energy REAL NOT NULL,
    asleep INTEGER NOT NULL,
    last_tick TEXT NOT NULL,
    last_action TEXT,
    last_note TEXT,
    last_item_id TEXT,
    likes TEXT NOT NULL,
    dislikes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS item (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    price INTEGER NOT NULL,
    hunger REAL NOT NULL,
    happiness REAL NOT NULL,
    energy REAL NOT NULL,
    blurb TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory (
    item_id TEXT PRIMARY KEY REFERENCES item (id),
    quantity INTEGER NOT NULL CHECK (quantity >= 0)
);
CREATE TABLE IF NOT EXISTS event_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    happened_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    item_id TEXT,
    note TEXT,
    score INTEGER,
    coins_delta INTEGER NOT NULL,
    xp_delta INTEGER NOT NULL,
    hunger_after REAL NOT NULL,
    happiness_after REAL NOT NULL,
    energy_after REAL NOT NULL,
    coins_after INTEGER NOT NULL,
    xp_after INTEGER NOT NULL,
    summary TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS event_log_happened_at ON event_log (happened_at);
"""


@dataclass
class PetRow:
    name: str
    xp: int
    coins: int
    hunger: float
    happiness: float
    energy: float
    asleep: bool
    last_tick: datetime
    last_action: str | None
    last_note: str | None
    last_item_id: str | None
    likes: frozenset[str]
    dislikes: frozenset[str]
    traits: dict[str, int]
    trait_note: str


@dataclass(frozen=True)
class StockRow:
    item: ItemDef
    quantity: int
    stance: str


@dataclass(frozen=True)
class ShopRow:
    item: ItemDef
    stance: str


@dataclass(frozen=True)
class EventRow:
    id: int
    happened_at: datetime
    kind: str
    item_id: str | None
    note: str | None
    score: int | None
    coins_delta: int
    xp_delta: int
    summary: str


def _iso(moment: datetime) -> str:
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat()


def _parse(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def _split_ids(text: str) -> frozenset[str]:
    return frozenset(part for part in text.split(",") if part)


def _join_ids(ids: frozenset[str]) -> str:
    return ",".join(sorted(ids))


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _version(conn: sqlite3.Connection) -> int:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
    row = conn.execute("SELECT version FROM schema_version").fetchone()
    if row is None:
        return 0
    return int(row["version"])


def _migrate_v2(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(pet)")}
    alters = (
        (
            "trait_playful",
            "ALTER TABLE pet ADD COLUMN trait_playful REAL NOT NULL DEFAULT 40",
        ),
        (
            "trait_shy",
            "ALTER TABLE pet ADD COLUMN trait_shy REAL NOT NULL DEFAULT 40",
        ),
        (
            "trait_curious",
            "ALTER TABLE pet ADD COLUMN trait_curious REAL NOT NULL DEFAULT 40",
        ),
        (
            "trait_affectionate",
            "ALTER TABLE pet ADD COLUMN trait_affectionate REAL NOT NULL DEFAULT 40",
        ),
        (
            "trait_grumpy",
            "ALTER TABLE pet ADD COLUMN trait_grumpy REAL NOT NULL DEFAULT 40",
        ),
        (
            "trait_note",
            "ALTER TABLE pet ADD COLUMN trait_note TEXT NOT NULL DEFAULT ''",
        ),
    )
    for name, sql in alters:
        if name not in columns:
            conn.execute(sql)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS memory_fact (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            fact_key TEXT NOT NULL,
            value TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (kind, fact_key)
        )
        """
    )


def ensure_ready(conn: sqlite3.Connection, now: datetime) -> None:
    """Create tables and the starting pet when the file is new."""
    version = _version(conn)
    if version < 1:
        conn.executescript(SCHEMA_V1)
        conn.execute("INSERT INTO schema_version (version) VALUES (1)")
        version = 1
    if version < 2:
        _migrate_v2(conn)
        conn.execute("UPDATE schema_version SET version = 2")
    _seed_items(conn)
    _seed_pet(conn, now)
    conn.commit()


def _seed_items(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) AS n FROM item").fetchone()["n"]
    if count:
        return
    conn.executemany(
        """
        INSERT INTO item (id, name, kind, price, hunger, happiness, energy, blurb)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                item.id,
                item.name,
                item.kind,
                item.price,
                item.hunger,
                item.happiness,
                item.energy,
                item.blurb,
            )
            for item in CATALOGUE
        ],
    )


def _seed_pet(conn: sqlite3.Connection, now: datetime) -> None:
    existing = conn.execute("SELECT id FROM pet WHERE id = 1").fetchone()
    if existing is not None:
        return
    conn.execute(
        """
        INSERT INTO pet (
            id, name, xp, coins, hunger, happiness, energy, asleep, last_tick,
            last_action, last_note, last_item_id, likes, dislikes
        ) VALUES (1, ?, ?, ?, ?, ?, ?, 0, ?, NULL, NULL, NULL, ?, ?)
        """,
        (
            DEFAULT_PET_NAME,
            START_XP,
            START_COINS,
            START_HUNGER,
            START_HAPPINESS,
            START_ENERGY,
            _iso(now),
            _join_ids(LIKES),
            _join_ids(DISLIKES),
        ),
    )
    conn.executemany(
        "INSERT INTO inventory (item_id, quantity) VALUES (?, ?)",
        list(STARTER_PACK),
    )


def _item_from_row(row: sqlite3.Row) -> ItemDef:
    kind = row["kind"]
    if kind not in ("food", "gift"):
        kind = "gift"
    return ItemDef(
        id=row["id"],
        name=row["name"],
        kind=kind,
        price=int(row["price"]),
        hunger=float(row["hunger"]),
        happiness=float(row["happiness"]),
        energy=float(row["energy"]),
        blurb=row["blurb"],
    )


def _stance(likes: frozenset[str], dislikes: frozenset[str], item_id: str) -> str:
    if item_id in likes:
        return "like"
    if item_id in dislikes:
        return "dislike"
    return "neutral"


def load_pet(conn: sqlite3.Connection) -> PetRow:
    row = conn.execute("SELECT * FROM pet WHERE id = 1").fetchone()
    if row is None:
        raise RuntimeError("The pet row is missing. ensure_ready was not called.")
    return PetRow(
        name=row["name"],
        xp=int(row["xp"]),
        coins=int(row["coins"]),
        hunger=float(row["hunger"]),
        happiness=float(row["happiness"]),
        energy=float(row["energy"]),
        asleep=bool(row["asleep"]),
        last_tick=_parse(row["last_tick"]),
        last_action=row["last_action"],
        last_note=row["last_note"],
        last_item_id=row["last_item_id"],
        likes=_split_ids(row["likes"]),
        dislikes=_split_ids(row["dislikes"]),
        traits={name: int(row[f"trait_{name}"]) for name in TRAITS},
        trait_note=row["trait_note"] or "",
    )


def save_pet(conn: sqlite3.Connection, pet: PetRow) -> None:
    conn.execute(
        """
        UPDATE pet SET
            name = ?, xp = ?, coins = ?, hunger = ?, happiness = ?, energy = ?,
            asleep = ?, last_tick = ?, last_action = ?, last_note = ?,
            last_item_id = ?, likes = ?, dislikes = ?,
            trait_playful = ?, trait_shy = ?, trait_curious = ?,
            trait_affectionate = ?, trait_grumpy = ?, trait_note = ?
        WHERE id = 1
        """,
        (
            pet.name,
            pet.xp,
            pet.coins,
            pet.hunger,
            pet.happiness,
            pet.energy,
            1 if pet.asleep else 0,
            _iso(pet.last_tick),
            pet.last_action,
            pet.last_note,
            pet.last_item_id,
            _join_ids(pet.likes),
            _join_ids(pet.dislikes),
            pet.traits.get("playful", 40),
            pet.traits.get("shy", 40),
            pet.traits.get("curious", 40),
            pet.traits.get("affectionate", 40),
            pet.traits.get("grumpy", 40),
            pet.trait_note,
        ),
    )


def load_item(conn: sqlite3.Connection, item_id: str) -> ItemDef | None:
    row = conn.execute("SELECT * FROM item WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        return None
    return _item_from_row(row)


def quantity_of(conn: sqlite3.Connection, item_id: str) -> int:
    row = conn.execute(
        "SELECT quantity FROM inventory WHERE item_id = ?",
        (item_id,),
    ).fetchone()
    if row is None:
        return 0
    return int(row["quantity"])


def set_quantity(conn: sqlite3.Connection, item_id: str, quantity: int) -> None:
    if quantity <= 0:
        conn.execute("DELETE FROM inventory WHERE item_id = ?", (item_id,))
        return
    conn.execute(
        """
        INSERT INTO inventory (item_id, quantity) VALUES (?, ?)
        ON CONFLICT(item_id) DO UPDATE SET quantity = excluded.quantity
        """,
        (item_id, quantity),
    )


def list_inventory(conn: sqlite3.Connection, pet: PetRow) -> list[StockRow]:
    rows = conn.execute(
        """
        SELECT item.*, inventory.quantity AS quantity
        FROM inventory
        JOIN item ON item.id = inventory.item_id
        WHERE inventory.quantity > 0
        ORDER BY item.kind, item.name
        """
    ).fetchall()
    return [
        StockRow(
            item=_item_from_row(row),
            quantity=int(row["quantity"]),
            stance=_stance(pet.likes, pet.dislikes, row["id"]),
        )
        for row in rows
    ]


def list_shop(conn: sqlite3.Connection, pet: PetRow) -> list[ShopRow]:
    rows = conn.execute("SELECT * FROM item ORDER BY kind, price, name").fetchall()
    return [
        ShopRow(
            item=_item_from_row(row),
            stance=_stance(pet.likes, pet.dislikes, row["id"]),
        )
        for row in rows
    ]


def write_event(
    conn: sqlite3.Connection,
    *,
    happened_at: datetime,
    kind: str,
    item_id: str | None,
    note: str | None,
    score: int | None,
    coins_delta: int,
    xp_delta: int,
    pet: PetRow,
    summary: str,
) -> None:
    conn.execute(
        """
        INSERT INTO event_log (
            happened_at, kind, item_id, note, score, coins_delta, xp_delta,
            hunger_after, happiness_after, energy_after, coins_after, xp_after, summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            _iso(happened_at),
            kind,
            item_id,
            note,
            score,
            coins_delta,
            xp_delta,
            pet.hunger,
            pet.happiness,
            pet.energy,
            pet.coins,
            pet.xp,
            summary,
        ),
    )


def list_events(conn: sqlite3.Connection, limit: int) -> list[EventRow]:
    safe = limit if limit > 0 else 1
    if safe > 100:
        safe = 100
    rows = conn.execute(
        """
        SELECT id, happened_at, kind, item_id, note, score,
               coins_delta, xp_delta, summary
        FROM event_log
        ORDER BY id DESC
        LIMIT ?
        """,
        (safe,),
    ).fetchall()
    return [
        EventRow(
            id=int(row["id"]),
            happened_at=_parse(row["happened_at"]),
            kind=row["kind"],
            item_id=row["item_id"],
            note=row["note"],
            score=None if row["score"] is None else int(row["score"]),
            coins_delta=int(row["coins_delta"]),
            xp_delta=int(row["xp_delta"]),
            summary=row["summary"],
        )
        for row in rows
    ]


@dataclass(frozen=True)
class FactRow:
    kind: str
    key: str
    value: str


def upsert_fact(
    conn: sqlite3.Connection,
    *,
    kind: str,
    key: str,
    value: str,
    now: datetime,
) -> None:
    conn.execute(
        """
        INSERT INTO memory_fact (kind, fact_key, value, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (kind, fact_key) DO UPDATE SET
            value = excluded.value,
            created_at = excluded.created_at
        """,
        (kind, key, value, _iso(now)),
    )


def list_facts(conn: sqlite3.Connection) -> list[FactRow]:
    rows = conn.execute(
        "SELECT kind, fact_key, value FROM memory_fact ORDER BY id"
    ).fetchall()
    found = []
    for row in rows:
        found.append(FactRow(kind=row["kind"], key=row["fact_key"], value=row["value"]))
    return found


def clear_facts(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM memory_fact")


def care_count(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT value FROM memory_fact WHERE kind = 'care_count' AND fact_key = 'count'"
    ).fetchone()
    if row is None:
        return 0
    try:
        return int(row["value"])
    except ValueError:
        return 0
