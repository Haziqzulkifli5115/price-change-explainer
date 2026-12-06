import pytest

flask = pytest.importorskip("flask")


@pytest.fixture()
def client(monkeypatch, tmp_path):
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("PCX_EXPORTS_DIR", str(root / "sample_data" / "sap_exports"))
    monkeypatch.setenv("PCX_COMPANY_DIR", str(root / "sample_data" / "company_excel"))
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    from pcx.web.app import create_app
    app = create_app()
    return app.test_client()


def test_pages_and_headers(client):
    r = client.get("/", environ_base={"REMOTE_ADDR": "127.0.0.1"})
    assert r.status_code == 200 and b"200001" in r.data
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    r = client.get("/product/200001", environ_base={"REMOTE_ADDR": "127.0.0.1"})
    assert r.status_code == 200 and b"No reason recorded" in r.data and b"sheet" in r.data


def test_local_only_and_csrf(client):
    assert client.get("/", environ_base={"REMOTE_ADDR": "10.0.0.5"}).status_code == 403
    assert client.post("/api/explain/200001", environ_base={"REMOTE_ADDR": "127.0.0.1"}).status_code == 403


def test_unknown_product_404(client):
    assert client.get("/product/999999", environ_base={"REMOTE_ADDR": "127.0.0.1"}).status_code == 404
