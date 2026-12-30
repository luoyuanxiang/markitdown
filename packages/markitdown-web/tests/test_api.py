from .conftest import TEST_FILES


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_capabilities(client):
    response = client.get("/api/capabilities")
    assert response.status_code == 200
    body = response.json()
    assert body["profiles"][0]["name"] == "local"
    assert body["profiles"][0]["available"] is True
    assert ".pdf" in body["allowed_extensions"]
    assert "max_file_bytes" in body["limits"]
    assert body["url_allowlist"] == ["example.com"]


def test_convert_file_json(client):
    data = (TEST_FILES / "test.json").read_bytes()
    response = client.post(
        "/api/convert/file",
        files={"file": ("test.json", data, "application/json")},
        data={"options": '{"profile":"local","strict_pdf":true}'},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok"
    assert body["markdown"]
    assert body["filename"] == "test.json"


def test_convert_file_rejects_executable(client):
    response = client.post(
        "/api/convert/file",
        files={"file": ("../evil.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert response.status_code == 415
    assert response.json()["error_code"] == "UNSUPPORTED_TYPE"


def test_convert_batch_mixed(client):
    good = (TEST_FILES / "test.json").read_bytes()
    bad = b"not a pdf"
    response = client.post(
        "/api/convert/batch",
        files=[
            ("files", ("test.json", good, "application/json")),
            ("files", ("fake.pdf", bad, "application/pdf")),
        ],
    )
    assert response.status_code == 200, response.text
    results = response.json()["results"]
    assert len(results) == 2
    assert results[0]["status"] == "ok"
    assert results[1]["status"] == "error"
    assert results[1]["error_code"] == "CONTENT_MISMATCH"


def test_convert_url_rejects_scheme_and_domain(client):
    bad_scheme = client.post(
        "/api/convert/url",
        json={"url": "file:///etc/passwd", "options": {"profile": "local"}},
    )
    assert bad_scheme.status_code == 400
    assert bad_scheme.json()["error_code"] == "INVALID_URL"

    bad_domain = client.post(
        "/api/convert/url",
        json={"url": "https://evil.example.org/", "options": {"profile": "local"}},
    )
    assert bad_domain.status_code == 403
    assert bad_domain.json()["error_code"] == "URL_NOT_ALLOWED"
