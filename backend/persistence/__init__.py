"""SQLite persistence for the pet, the cupboard, and the event log.

The game rules stay in :mod:`backend.game_logic`. This package only reads
and writes rows. :mod:`backend.state` is the door the HTTP layer uses.

``sqlite3`` from the standard library is enough. The schema is four tables
plus a version row, and a query is a handful of parameters. SQLAlchemy
would add a second way to describe those tables before the queries are
interesting. The choice is written up in ``docs/learning/phase-02.md``.
"""

from backend.persistence.sqlite_store import (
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

__all__ = [
    "care_count",
    "clear_facts",
    "connect",
    "ensure_ready",
    "list_events",
    "list_facts",
    "list_inventory",
    "list_shop",
    "load_item",
    "load_pet",
    "quantity_of",
    "save_pet",
    "set_quantity",
    "upsert_fact",
    "write_event",
]
