"""The app starts, serves its page and answers its API."""

from plants import config


def test_meta(client):
    r = client.get("/api/meta")
    assert r.status_code == 200
    data = r.json()
    assert data == {"name": "Plants", "version": config.VERSION, "running_in_ha": False}


def test_index_uses_relative_links(client):
    r = client.get("/")
    assert r.status_code == 200
    html = r.text
    assert "{{v}}" not in html
    # Ingress serves the app under a path prefix, so links must not start with "/".
    assert 'href="static/app.css' in html and 'src="static/app.js' in html
    assert 'href="/' not in html and 'src="/' not in html


def test_static_files(client):
    assert client.get("/static/app.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200


def test_unknown_api_path_is_json(client):
    r = client.get("/api/nothing-here")
    assert r.status_code == 404
    assert "error" in r.json()


def test_ingress_only_blocks_other_clients(client, monkeypatch):
    monkeypatch.setattr(config, "INGRESS_ONLY", True)
    # The test client connects as "testclient", not as the Ingress proxy.
    assert client.get("/api/meta").status_code == 403
