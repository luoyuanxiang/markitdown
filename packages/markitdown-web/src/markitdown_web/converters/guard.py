"""Deterministic filename, size and content-signature guards."""

from __future__ import annotations

import os
import re
from ..config import ALLOWED_EXTENSIONS, Settings

_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_PATH_SEPARATORS = re.compile(r"[\\/]+")


class WebError(Exception):
    """Structured error returned to the browser.

    Must stay a plain Exception subclass: ASGI exception handlers assign
    ``__traceback__``, which a frozen dataclass would reject.
    """

    def __init__(self, error_code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code

    def __str__(self) -> str:  # pragma: no cover - display helper
        return f"{self.error_code}: {self.message}"


def sanitize_filename(raw: str) -> str:
    """Strip directories and control characters; keep a safe display name."""
    normalized = _PATH_SEPARATORS.sub("/", raw or "")
    name = normalized.rsplit("/", 1)[-1]
    name = _CONTROL_CHARS.sub("", name)
    name = name.strip().strip(".").strip()
    if not name:
        return "upload"
    return name[:128]


def _signature_ok(extension: str, data: bytes) -> bool:
    head = data[:512]
    if extension == ".pdf":
        return head.lstrip().startswith(b"%PDF-")
    if extension in {".docx", ".pptx", ".xlsx", ".zip", ".epub", ".ipynb"}:
        return head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06")
    if extension in {".xls", ".msg"}:
        return head.startswith(_OLE_MAGIC)
    if extension == ".jpg" or extension == ".jpeg":
        return head.startswith(b"\xff\xd8\xff")
    if extension == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if extension == ".gif":
        return head.startswith((b"GIF87a", b"GIF89a"))
    if extension == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if extension == ".wav":
        return head[:4] == b"RIFF" and head[8:12] == b"WAVE"
    if extension == ".mp3":
        return head.startswith(b"ID3") or head.startswith(b"\xff\xfb") or head.startswith(b"\xff\xf3")
    if extension in {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".html", ".htm", ".rss"}:
        # Text formats must not contain NUL bytes (binary disguised as text).
        return b"\x00" not in data[:4096]
    return True


def _looks_executable(data: bytes) -> bool:
    head = data[:512]
    return (
        head.startswith(b"MZ")           # Windows PE / EXE
        or head.startswith(b"\x7fELF")   # Linux ELF
        or head.startswith(b"#!")        # Shell / script shebang
        or head.startswith(b"\xca\xfe\xba\xbe")  # Java / Mach-O fat binary
    )


def validate_upload(
    raw_filename: str,
    data: bytes,
    settings: Settings,
    *,
    max_bytes: int | None = None,
) -> tuple[str, str]:
    """Validate a single uploaded file and return (safe_filename, extension)."""
    filename = sanitize_filename(raw_filename)
    extension = os.path.splitext(filename)[1].lower()

    if not extension or extension not in ALLOWED_EXTENSIONS:
        raise WebError(
            "UNSUPPORTED_TYPE",
            f"不支持的文件类型：{extension or '无扩展名'}",
            status_code=415,
        )

    limit = max_bytes if max_bytes is not None else settings.max_file_bytes
    if len(data) == 0:
        raise WebError("EMPTY_FILE", "文件为空，无法转换")
    if len(data) > limit:
        raise WebError(
            "FILE_TOO_LARGE",
            f"文件超过上限（{limit // (1024 * 1024)} MB）",
            status_code=413,
        )
    if _looks_executable(data):
        raise WebError("EXECUTABLE_BLOCKED", "已拦截可执行文件", status_code=415)
    if not _signature_ok(extension, data):
        raise WebError(
            "CONTENT_MISMATCH",
            "文件内容与扩展名不匹配，已拒绝转换",
            status_code=415,
        )
    return filename, extension


def validate_batch(files: list[tuple[str, bytes]], settings: Settings) -> None:
    """Enforce batch-level count and total-size budgets."""
    if not files:
        raise WebError("EMPTY_BATCH", "请至少选择一个文件")
    if len(files) > settings.max_batch_files:
        raise WebError(
            "TOO_MANY_FILES",
            f"单次最多上传 {settings.max_batch_files} 个文件",
            status_code=413,
        )
    total = sum(len(data) for _, data in files)
    if total > settings.max_batch_total_bytes:
        raise WebError(
            "BATCH_TOO_LARGE",
            f"批量文件总大小超过上限（{settings.max_batch_total_bytes // (1024 * 1024)} MB）",
            status_code=413,
        )
