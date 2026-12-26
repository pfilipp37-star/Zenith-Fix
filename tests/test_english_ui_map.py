"""Static checks for English navigation UI and detailed map integration."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web_navigation"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_navigation_interface_is_english_and_has_map_navigation():
    html = read("web_navigation/index.html")
    assert '<html lang="en">' in html
    assert "/assets/vendor/leaflet/leaflet.js" in html
    assert (WEB/'vendor/leaflet/leaflet.js').is_file()
    assert "https://www.openstreetmap.org/search" in html
    assert "City view" in html
    assert "Map credits" in html
    assert not re.search(r"[А-Яа-яЁё]", html)


def test_all_javascript_controls_are_present():
    html = read("web_navigation/index.html")
    js = read("web_navigation/app.js")
    ids = set(re.findall(r'id="([^"]+)"', html))
    referenced = set(re.findall(r"\$\('([^']+)'\)", js))
    assert referenced <= ids, sorted(referenced - ids)
    assert "tile.openstreetmap.org" in js
    assert "initOffline" in js
    assert "world.json" in js
    assert "position.estimated_radius_m" in js
    assert "navigator.geolocation" not in js
    assert "getCurrentPosition" not in js
    assert not re.search(r"[А-Яа-яЁё]", js)


def test_backend_and_training_window_messages_are_english():
    for path in [
        "navigation_app.py",
        "zenith/plate.py",
        "zenith/navigation.py",
        "zenith/autotrain.py",
        "training_window.py",
    ]:
        assert not re.search(r"[А-Яа-яЁё]", read(path)), path


def test_location_is_not_faked_by_the_map():
    js = read("web_navigation/app.js")
    # Map presentation must use the solver result, not a hardcoded city.
    assert "position.latitude" in js
    assert "position.longitude" in js
    assert "The true location error is unknown" not in js  # text is intentionally a qualified estimate
    assert "GPS-FREE EXPERIMENT" in read("web_navigation/index.html")


def test_all_published_report_pages_are_english():
    for path in WEB.glob('*.html'):
        text=path.read_text(encoding='utf-8')
        assert '<html lang="en">' in text,path.name
        assert not re.search(r'[А-Яа-яЁё]',text),path.name
