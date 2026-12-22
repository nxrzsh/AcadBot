"""Guards on the bundled frontend: it must stay self-contained and free of injection shortcuts."""
import re
from pathlib import Path

import httpx
import pytest

from app.main import create_app

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
SOURCES = [p for p in FRONTEND.rglob("*") if p.suffix in {".html", ".css", ".js"}]
SCRIPTS = [p for p in SOURCES if p.suffix == ".js"]


def read(path):
    return path.read_text(encoding="utf-8")


def test_there_is_a_frontend_to_check():
    assert (FRONTEND / "index.html").is_file() and len(SCRIPTS) >= 5


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: str(p.relative_to(FRONTEND)))
def test_nothing_reaches_outside_this_server(path):
    # The SVG namespace is a name the browser never fetches, so it is the one allowed exception.
    text = read(path).replace("http://www.w3.org/2000/svg", "")
    assert not re.search(r"https?://", text), "absolute URL found: the frontend must not contact other servers"
    assert "//cdn" not in text and "@import" not in text


@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: str(p.relative_to(FRONTEND)))
def test_no_way_to_turn_text_into_markup_or_code(path):
    text = read(path)
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "javascript:", "setTimeout(\"", "setInterval(\""):
        assert banned not in text, banned


def test_the_page_has_no_inline_scripts_styles_or_handlers():
    html = read(FRONTEND / "index.html")
    assert not re.search(r"<script(?![^>]*\bsrc=)", html)
    assert "<style" not in html and not re.search(r"\son\w+\s*=", html) and " style=" not in html


def test_every_file_the_page_and_scripts_refer_to_exists():
    html = read(FRONTEND / "index.html")
    for ref in re.findall(r'(?:src|href)="([^"#]+)"', html):
        if not ref.startswith("data:"):
            assert (FRONTEND / ref).is_file(), ref
    for script in SCRIPTS:
        for ref in re.findall(r'from\s+"(\.[^"]+)"', read(script)) + re.findall(r'import\("(\.[^"]+)"\)', read(script)):
            assert (script.parent / ref).resolve().is_file(), f"{script.name} imports missing {ref}"
    for css in FRONTEND.rglob("*.css"):
        for ref in re.findall(r"url\(['\"]?([^)'\"]+)['\"]?\)", read(css)):
            if not ref.startswith("data:"):
                assert (css.parent / ref).resolve().is_file(), f"{css.name} refers to missing {ref}"


def test_fonts_are_bundled_with_their_licences():
    fonts = (
        ("PixelifySans.ttf", "OFL-PixelifySans.txt"),
        ("PressStart2P-Regular.ttf", "OFL-PressStart2P.txt"),
        ("AtkinsonHyperlegible-Regular.ttf", "OFL-AtkinsonHyperlegible.txt"),
        ("AtkinsonHyperlegible-Bold.ttf", "OFL-AtkinsonHyperlegible.txt"),
    )
    for font, licence in fonts:
        assert (FRONTEND / "fonts" / font).stat().st_size > 10_000
        assert "SIL Open Font License" in read(FRONTEND / "fonts" / licence)


def test_the_page_declares_language_viewport_and_title():
    html = read(FRONTEND / "index.html")
    assert '<html lang="en"' in html and 'name="viewport"' in html and "<title>" in html
    assert 'type="module"' in html and "<noscript>" in html


def test_colours_live_in_the_theme_file_only():
    for css in FRONTEND.rglob("*.css"):
        if css.name != "theme.css":
            assert not re.search(r"#[0-9a-fA-F]{3,8}\b", read(css)), f"{css.name} has a hard-coded colour; use a theme variable"


async def test_fonts_and_scripts_are_served_with_sensible_types():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(frontend_enabled=True)), base_url="http://test") as client:
        font = await client.get("/fonts/PixelifySans.ttf")
        script = await client.get("/js/main.js")
        css = await client.get("/css/theme.css")
    assert font.status_code == 200 and "font" in font.headers["content-type"]
    assert script.status_code == 200 and "javascript" in script.headers["content-type"]
    assert css.status_code == 200 and css.headers["content-type"].startswith("text/css")


@pytest.mark.parametrize("path", [p for p in SCRIPTS if p.name != "ui.js"], ids=lambda p: str(p.relative_to(FRONTEND)))
def test_lists_that_may_hold_nothing_go_through_render(path):
    # replaceChildren turns a null child into the text "null" on the page; render() skips it.
    # A call spread over several lines is where an optional child tends to hide, so use render() there.
    assert not re.search(r"\.replaceChildren\(\s*\n", read(path))
