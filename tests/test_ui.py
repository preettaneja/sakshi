"""Static pages and error handling that a visitor actually sees."""


def test_unknown_page_gets_friendly_html_404(env):
    r = env.get("/no-such-page", headers={"accept": "text/html"})
    assert r.status_code == 404 and "text/html" in r.headers["content-type"] and "Page not found" in r.text


def test_api_404_stays_json(env):
    r = env.get("/api/assets/NOPE", headers={"accept": "text/html"})
    assert r.status_code == 404 and r.json()["detail"]


def test_shell_pages_load(env):
    for path in ("/", "/verify.html", "/inspector.html", "/qr-sheet.html", "/chrome.js", "/explore.js"):
        assert env.get(path).status_code == 200, path


def test_qr_label_is_a_standalone_svg(env):
    r = env.get("/api/qr/RD-0001.svg")
    assert r.status_code == 200 and 'xmlns="http://www.w3.org/2000/svg"' in r.text


def test_api_reference_is_self_hosted(env):
    r = env.get("/docs")
    assert r.status_code == 200 and "api.js" in r.text and "cdn" not in r.text.lower()
    assert env.get("/openapi.json").status_code == 200
