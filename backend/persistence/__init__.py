"""Home for phase 2 persistence.

Nothing in this package is imported by the game yet. Phase 2 will keep the
pet in SQLite. The replacement should sit behind :mod:`backend.state` so
:mod:`backend.game_logic` stays a set of pure functions.

Do not open a database connection from this file until that phase is built.
"""
