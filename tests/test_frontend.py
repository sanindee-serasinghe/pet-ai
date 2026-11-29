"""Guards on the browser code. It must not build HTML from data."""

from backend.config import FRONTEND_DIR

BANNED = ("innerHTML", "insertAdjacentHTML", "document.write", "eval(")


def test_frontend_does_not_inject_html():
    scripts = sorted(FRONTEND_DIR.glob("*.js"))
    assert {path.name for path in scripts} == {"chat.js", "game.js", "pet.js", "ui.js"}
    combined = "\n".join(path.read_text(encoding="utf-8") for path in scripts)
    page = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    for banned in BANNED:
        assert banned not in combined
        assert banned not in page
    assert "textContent" in combined


def test_room_markup_has_the_phase_one_controls():
    page = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    labels = ("Feed", "Play", "Pet", "Sleep", "Inventory", "Shop", "Activities", "Chat")
    for label in labels:
        assert label in page
    assert 'id="pet"' in page
    assert 'id="speech"' in page
