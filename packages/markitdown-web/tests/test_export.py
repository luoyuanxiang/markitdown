from .conftest import TEST_FILES

SAMPLE = """# 季度报告

## 营收概览

这是一段**加粗**与*斜体*文字，包含 `inline code` 和 [链接](https://example.com)。

- 第一项
- 第二项

1. 步骤一
2. 步骤二

| 产品 | Q3 | 环比 |
| --- | --- | --- |
| 手工具 | 4210k | +6.4% |
| 电动工具 | 2875k | -4.5% |

```python
print("hello")
```

> 引用段落

---
"""


def test_capabilities_expose_export_formats(client):
    body = client.get("/api/capabilities").json()
    keys = [item["key"] for item in body["export_formats"]]
    assert keys == ["pdf", "docx", "pptx", "xlsx", "html"]
    assert "max_markdown_bytes" in body["limits"]


def test_export_all_formats(client):
    expected = {
        "pdf": b"%PDF",
        "docx": b"PK",
        "pptx": b"PK",
        "xlsx": b"PK",
        "html": b"<!doctype html>",
    }
    for fmt, magic in expected.items():
        response = client.post(
            "/api/export",
            json={"markdown": SAMPLE, "format": fmt, "filename": "../季度报告.md"},
        )
        assert response.status_code == 200, (fmt, response.text)
        assert response.content.startswith(magic)
        assert len(response.content) > 100
        assert response.headers["x-export-format"] == fmt
        assert "attachment" in response.headers["content-disposition"]


def test_export_html_sanitizes_markup_and_remote_images(client):
    source = SAMPLE + '\n<script>alert(1)</script>\n![remote](https://example.com/a.png)\n'
    response = client.post("/api/export", json={"markdown": source, "format": "html"})
    assert response.status_code == 200
    body = response.text
    assert "<script" not in body
    assert "https://example.com/a.png" not in body
    assert "<table>" in body
    assert "季度报告" in body


def test_export_pdf_contains_cjk_font(client):
    response = client.post("/api/export", json={"markdown": SAMPLE, "format": "pdf"})
    assert response.status_code == 200
    assert b"Noto Sans CJK" in response.content or len(response.content) > 20_000


def test_export_rejects_oversized_markdown(client):
    response = client.post(
        "/api/export",
        json={"markdown": "x" * (3 * 1024 * 1024), "format": "html"},
    )
    assert response.status_code == 413
    assert response.json()["error_code"] == "MARKDOWN_TOO_LARGE"


def test_roundtrip_convert_then_export(client):
    data = (TEST_FILES / "test.json").read_bytes()
    converted = client.post(
        "/api/convert/file",
        files={"file": ("test.json", data, "application/json")},
    )
    assert converted.status_code == 200
    markdown = converted.json()["markdown"]
    assert markdown
    exported = client.post(
        "/api/export",
        json={"markdown": markdown, "format": "pdf", "filename": "test.json"},
    )
    assert exported.status_code == 200
    assert exported.content.startswith(b"%PDF")
