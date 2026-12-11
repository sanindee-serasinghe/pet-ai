"""The pet the HTTP layer talks to.

Each call opens SQLite, catches decay up from the saved timestamp, applies
one rule, and writes the row back. Nothing important is kept in memory, so
a new process continues the same pet. The pure numbers still live in
:mod:`backend.game_logic`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Lock

from backend.catalogue import ItemDef, item_by_id
from backend.config import database_path
from backend.game_logic import (
    MAX_STACK,
    START_COINS,
    START_ENERGY,
    START_HAPPINESS,
    START_HUNGER,
    START_XP,
    Needs,
    apply_action,
    apply_coins,
    apply_item,
    apply_time,
    describe_event,
    displayed_mood,
    level_for_xp,
    present_need,
    resolve_play,
)
from backend.llm.prompt import VoiceFacts
from backend.memory.extract import (
    Fact,
    extract_player_name,
    fact_for_care,
    render_memory,
)
from backend.memory.session import (
    clear_client,
    recent_turns,
    remember_exchange,
    reset_sessions,
)
from backend.persistence import (
    care_count,
    clear_facts,
    connect,
    ensure_ready,
    list_events,
    list_facts,
    list_inventory,
    list_shop,
    load_item,
    load_pet,
    quantity_of,
    save_pet,
    set_quantity,
    upsert_fact,
    write_event,
)
from backend.persistence.sqlite_store import EventRow, PetRow, ShopRow, StockRow
from backend.personality.traits import (
    dominant_trait,
    drift_for_action,
    drift_for_neglect,
    tone_line,
)

_lock = Lock()


class RuleBroken(Exception):
    """A legal request the rules refuse. The HTTP layer turns it into a status."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass(frozen=True)
class InventoryItem:
    id: str
    name: str
    kind: str
    quantity: int
    stance: str
    hunger: float
    happiness: float
    energy: float


@dataclass(frozen=True)
class ShopItem:
    id: str
    name: str
    kind: str
    price: int
    stance: str
    hunger: float
    happiness: float
    energy: float
    blurb: str


@dataclass(frozen=True)
class GameEvent:
    id: int
    happened_at: datetime
    kind: str
    item_id: str | None
    note: str | None
    score: int | None
    summary: str


@dataclass(frozen=True)
class PetSnapshot:
    """A copy the caller can keep. Mutating it does not change the database."""

    name: str
    xp: int
    coins: int
    needs: Needs
    asleep: bool
    last_action: str | None
    last_note: str | None
    last_item_id: str | None
    server_time: datetime
    inventory: tuple[InventoryItem, ...]
    likes: tuple[str, ...]
    dislikes: tuple[str, ...]
    traits: dict[str, int]
    trait_note: str
    tone: str


def _now() -> datetime:
    return datetime.now(UTC)


def _needs(pet: PetRow) -> Needs:
    return Needs(pet.hunger, pet.happiness, pet.energy)


def _write_needs(pet: PetRow, needs: Needs) -> None:
    pet.hunger = needs.hunger
    pet.happiness = needs.happiness
    pet.energy = needs.energy


def _advance(pet: PetRow, now: datetime) -> bool:
    """Apply elapsed time. Return True when a nap fills the energy bar."""
    elapsed = (now - pet.last_tick).total_seconds()
    if elapsed <= 0:
        return False
    asleep = pet.asleep
    needs = apply_time(_needs(pet), elapsed, asleep=asleep)
    _write_needs(pet, needs)
    shift = drift_for_neglect(pet.traits, elapsed, asleep=asleep)
    pet.traits = shift.traits
    if shift.note != "no change":
        pet.trait_note = shift.note
    pet.last_tick = now
    if pet.asleep and pet.energy >= 100:
        pet.asleep = False
        return True
    return False


def _stance(pet: PetRow, item_id: str) -> str:
    if item_id in pet.likes:
        return "like"
    if item_id in pet.dislikes:
        return "dislike"
    return "neutral"


def _inventory(conn, pet: PetRow) -> tuple[InventoryItem, ...]:
    rows: list[StockRow] = list_inventory(conn, pet)
    return tuple(
        InventoryItem(
            id=row.item.id,
            name=row.item.name,
            kind=row.item.kind,
            quantity=row.quantity,
            stance=row.stance,
            hunger=row.item.hunger,
            happiness=row.item.happiness,
            energy=row.item.energy,
        )
        for row in rows
    )


def _taste_names(item_ids: frozenset[str]) -> tuple[str, ...]:
    names: list[str] = []
    for item_id in sorted(item_ids):
        item = item_by_id(item_id)
        names.append(item.name if item is not None else item_id)
    return tuple(names)


def _snapshot(conn, pet: PetRow, now: datetime) -> PetSnapshot:
    return PetSnapshot(
        name=pet.name,
        xp=pet.xp,
        coins=pet.coins,
        needs=_needs(pet),
        asleep=pet.asleep,
        last_action=pet.last_action,
        last_note=pet.last_note,
        last_item_id=pet.last_item_id,
        server_time=now,
        inventory=_inventory(conn, pet),
        likes=_taste_names(pet.likes),
        dislikes=_taste_names(pet.dislikes),
        traits=dict(pet.traits),
        trait_note=pet.trait_note,
        tone=dominant_trait(pet.traits),
    )


def _remember(
    conn,
    pet: PetRow,
    now: datetime,
    *,
    kind: str,
    item: ItemDef | None,
    note: str | None,
    score: int | None,
    coins_before: int,
    xp_before: int,
) -> None:
    write_event(
        conn,
        happened_at=now,
        kind=kind,
        item_id=None if item is None else item.id,
        note=note,
        score=score,
        coins_delta=pet.coins - coins_before,
        xp_delta=pet.xp - xp_before,
        pet=pet,
        summary=describe_event(
            kind=kind,
            note=note,
            item_name=None if item is None else item.name,
            score=score,
        ),
    )


def _grow_from_care(conn, pet: PetRow, now: datetime, item: ItemDef | None) -> None:
    """Traits and memories follow the action. The model is not involved."""
    kind = pet.last_action or ""
    shift = drift_for_action(pet.traits, kind, pet.last_note)
    pet.traits = shift.traits
    pet.trait_note = shift.note
    count = care_count(conn)
    if kind in {"feed", "play", "pet", "gift"}:
        count += 1
    item_name = None if item is None else item.name
    for fact in fact_for_care(kind, item_name, pet.last_note, count):
        upsert_fact(conn, kind=fact.kind, key=fact.key, value=fact.value, now=now)


def _require_awake(pet: PetRow) -> None:
    if pet.asleep:
        raise RuleBroken(409, "Mochi is asleep.")


def _apply_item(conn, pet: PetRow, item_id: str, kind: str) -> None:
    _require_awake(pet)
    item = load_item(conn, item_id)
    if item is None:
        raise RuleBroken(404, "No such item.")
    if item.kind != kind:
        if kind == "food":
            raise RuleBroken(422, "That isn't food.")
        raise RuleBroken(422, "That isn't a gift.")
    owned = quantity_of(conn, item_id)
    if owned < 1:
        raise RuleBroken(409, f"You don't have a {item.name.lower()}.")
    result = apply_item(
        _needs(pet),
        kind=item.kind,
        hunger=item.hunger,
        happiness=item.happiness,
        energy=item.energy,
        stance=_stance(pet, item.id),
    )
    if result.note != "full":
        set_quantity(conn, item_id, owned - 1)
    _write_needs(pet, result.needs)
    pet.xp += result.xp_delta
    pet.last_action = kind if kind == "gift" else "feed"
    pet.last_note = result.note
    pet.last_item_id = item.id


def _apply(
    conn,
    pet: PetRow,
    action: str,
    item_id: str | None,
    score: int | None,
) -> None:
    coins_before = pet.coins
    xp_before = pet.xp
    item: ItemDef | None = None
    played: int | None = None
    if action in ("feed", "gift"):
        if item_id is None:
            raise RuleBroken(422, "Choose an item.")
        _apply_item(conn, pet, item_id, "food" if action == "feed" else "gift")
        item = load_item(conn, item_id)
    elif action == "play":
        _require_awake(pet)
        if score is None:
            raise RuleBroken(422, "The game needs a score.")
        result = resolve_play(_needs(pet), score)
        _write_needs(pet, result.needs)
        pet.coins = apply_coins(pet.coins, result.coins_delta)
        pet.xp += result.xp_delta
        pet.last_action = "play"
        pet.last_note = result.note
        pet.last_item_id = None
        played = score
    elif action == "pet":
        _require_awake(pet)
        result = apply_action(_needs(pet), pet.coins, "pet")
        _write_needs(pet, result.needs)
        pet.coins = apply_coins(pet.coins, result.coins_delta)
        pet.xp += result.xp_delta
        pet.last_action = "pet"
        pet.last_note = result.note
        pet.last_item_id = None
    elif action == "sleep":
        if pet.asleep:
            raise RuleBroken(409, "Mochi is already asleep.")
        pet.asleep = True
        pet.last_action = "sleep"
        pet.last_note = "sleep"
        pet.last_item_id = None
    elif action == "wake":
        if not pet.asleep:
            raise RuleBroken(409, "Mochi is already awake.")
        pet.asleep = False
        pet.last_action = "wake"
        pet.last_note = "wake"
        pet.last_item_id = None
    else:
        raise RuleBroken(422, "Unknown action.")
    _remember(
        conn,
        pet,
        pet.last_tick,
        kind=pet.last_action or action,
        item=item,
        note=pet.last_note,
        score=played,
        coins_before=coins_before,
        xp_before=xp_before,
    )
    _grow_from_care(conn, pet, pet.last_tick, item)


def _session(mutator):
    with _lock:
        now = _now()
        conn = connect(database_path())
        try:
            ensure_ready(conn, now)
            pet = load_pet(conn)
            woke = _advance(pet, now)
            if woke:
                pet.last_action = "wake"
                pet.last_note = "rested"
                _remember(
                    conn,
                    pet,
                    now,
                    kind="wake",
                    item=None,
                    note="rested",
                    score=None,
                    coins_before=pet.coins,
                    xp_before=pet.xp,
                )
            try:
                mutator(conn, pet, now)
            except RuleBroken:
                save_pet(conn, pet)
                conn.commit()
                raise
            save_pet(conn, pet)
            conn.commit()
            return _snapshot(conn, pet, now)
        finally:
            conn.close()


def snapshot() -> PetSnapshot:
    """Decay up to the current moment and return the pet."""

    def _touch(conn, pet: PetRow, now: datetime) -> None:
        del conn, now
        return None

    return _session(_touch)


def perform(
    action: str,
    item_id: str | None = None,
    score: int | None = None,
) -> PetSnapshot:
    """Decay first, then apply ``action``, so acting cannot skip time."""

    def _act(conn, pet: PetRow, now: datetime) -> None:
        del now
        _apply(conn, pet, action, item_id, score)

    return _session(_act)


def buy(item_id: str) -> PetSnapshot:
    """Spend coins on one catalogue item and put it in the inventory."""

    def _buy(conn, pet: PetRow, now: datetime) -> None:
        _require_awake(pet)
        item = load_item(conn, item_id)
        if item is None:
            raise RuleBroken(404, "No such item.")
        owned = quantity_of(conn, item.id)
        if owned >= MAX_STACK:
            raise RuleBroken(409, "The cupboard is full of those.")
        if pet.coins < item.price:
            raise RuleBroken(409, "Not enough coins.")
        coins_before = pet.coins
        xp_before = pet.xp
        pet.coins = apply_coins(pet.coins, -item.price)
        set_quantity(conn, item.id, owned + 1)
        pet.last_action = "shop"
        pet.last_note = "bought"
        pet.last_item_id = item.id
        _remember(
            conn,
            pet,
            now,
            kind="shop",
            item=item,
            note="bought",
            score=None,
            coins_before=coins_before,
            xp_before=xp_before,
        )

    return _session(_buy)


def shop_list() -> tuple[ShopItem, ...]:
    with _lock:
        now = _now()
        conn = connect(database_path())
        try:
            ensure_ready(conn, now)
            pet = load_pet(conn)
            rows: list[ShopRow] = list_shop(conn, pet)
            return tuple(
                ShopItem(
                    id=row.item.id,
                    name=row.item.name,
                    kind=row.item.kind,
                    price=row.item.price,
                    stance=row.stance,
                    hunger=row.item.hunger,
                    happiness=row.item.happiness,
                    energy=row.item.energy,
                    blurb=row.item.blurb,
                )
                for row in rows
            )
        finally:
            conn.close()


def recent_events(limit: int = 20) -> tuple[GameEvent, ...]:
    with _lock:
        now = _now()
        conn = connect(database_path())
        try:
            ensure_ready(conn, now)
            rows: list[EventRow] = list_events(conn, limit)
            return tuple(
                GameEvent(
                    id=row.id,
                    happened_at=row.happened_at,
                    kind=row.kind,
                    item_id=row.item_id,
                    note=row.note,
                    score=row.score,
                    summary=row.summary,
                )
                for row in rows
            )
        finally:
            conn.close()


def reset_for_tests(
    *,
    hunger: float = START_HUNGER,
    happiness: float = START_HAPPINESS,
    energy: float = START_ENERGY,
    coins: int = START_COINS,
    xp: int = START_XP,
) -> None:
    """Delete the database and seed a known pet. Not an HTTP route."""
    path = database_path()
    if path.exists():
        path.unlink()
    now = _now()
    conn = connect(path)
    try:
        ensure_ready(conn, now)
        pet = load_pet(conn)
        pet.hunger = hunger
        pet.happiness = happiness
        pet.energy = energy
        pet.coins = coins if coins > 0 else 0
        pet.xp = xp if xp > 0 else 0
        pet.asleep = False
        pet.last_tick = now
        pet.last_action = None
        pet.last_note = None
        pet.last_item_id = None
        pet.trait_note = ""
        save_pet(conn, pet)
        conn.commit()
    finally:
        conn.close()
    reset_sessions()


def _open():
    now = _now()
    conn = connect(database_path())
    ensure_ready(conn, now)
    return conn, now


def saved_facts() -> list[Fact]:
    with _lock:
        conn, _now_unused = _open()
        del _now_unused
        try:
            return [Fact(row.kind, row.key, row.value) for row in list_facts(conn)]
        finally:
            conn.close()


def voice_context(client_key: str, time_of_day: str) -> VoiceFacts:
    """Facts for one spoken reply. Reading them ticks the clock, nothing else."""
    snap = snapshot()
    mood = "sleepy" if snap.asleep else displayed_mood(snap.needs)
    memories = render_memory(saved_facts(), recent_turns(client_key))
    return VoiceFacts(
        name=snap.name,
        mood=mood,
        hunger=present_need(snap.needs.hunger),
        happiness=present_need(snap.needs.happiness),
        energy=present_need(snap.needs.energy),
        level=level_for_xp(snap.xp),
        asleep=snap.asleep,
        likes=snap.likes,
        dislikes=snap.dislikes,
        time_of_day=time_of_day,
        memories=memories,
        tone=tone_line(snap.traits),
    )


def note_chat(client_key: str, message: str, reply: str) -> None:
    """Store a short exchange and, if the words match, a player name."""
    remember_exchange(client_key, message, reply)
    name = extract_player_name(message)
    if name is None:
        return
    with _lock:
        conn, now = _open()
        try:
            upsert_fact(conn, kind="player_name", key="name", value=name, now=now)
            conn.commit()
        finally:
            conn.close()


def memory_lines(client_key: str) -> tuple[list[Fact], list[str]]:
    facts = saved_facts()
    recent = [f"{turn.role}: {turn.text}" for turn in recent_turns(client_key)]
    return facts, recent


def clear_memory(client_key: str) -> None:
    """Drop saved facts and this client's recent chat. The event log stays."""
    clear_client(client_key)
    with _lock:
        conn, _now_unused = _open()
        del _now_unused
        try:
            clear_facts(conn)
            conn.commit()
        finally:
            conn.close()


def load_demo() -> PetSnapshot:
    """A known mid-game room for screenshots and first looks. Not a paid unlock."""
    reset_for_tests(hunger=82, happiness=86, energy=74, coins=24, xp=22)
    with _lock:
        conn, now = _open()
        try:
            pet = load_pet(conn)
            pet.traits = {
                "playful": 58,
                "shy": 34,
                "curious": 46,
                "affectionate": 55,
                "grumpy": 28,
            }
            pet.trait_note = "sample day"
            save_pet(conn, pet)
            samples = (
                ("player_name", "name", "Sam"),
                ("favourite_food", "food", "Strawberry"),
                ("gift", "Yarn ball", "Yarn ball"),
                ("care_count", "count", "3"),
            )
            for kind, key, value in samples:
                upsert_fact(conn, kind=kind, key=key, value=value, now=now)
            conn.commit()
        finally:
            conn.close()
    return snapshot()
