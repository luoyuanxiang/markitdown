"""确定性的文件名、大小与内容签名校验。

上传入口的第一道防线：扩展名白名单、文件名净化、可执行拦截与文件头比对。
所有判断都不依赖外部服务，失败时抛出带稳定错误码的 ``WebError``。
"""

from __future__ import annotations

import os
import re
from ..config import ALLOWED_EXTENSIONS, Settings

_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_PATH_SEPARATORS = re.compile(r"[\\/]+")


class WebError(Exception):
    """返回给浏览器的结构化业务错误。

    必须保持为普通 ``Exception`` 子类：ASGI 异常处理器会写入 ``__traceback__``，
    冻结 dataclass 会因不可赋值而抛出 ``FrozenInstanceError``。

    属性:
        error_code: 机器可读的错误码。
        message: 面向用户的错误说明。
        status_code: HTTP 状态码，默认 400。
    """

    def __init__(self, error_code: str, message: str, status_code: int = 400) -> None:
        """初始化错误对象。

        参数:
            error_code: 机器可读的错误码。
            message: 面向用户的错误说明。
            status_code: HTTP 状态码。
        """
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code

    def __str__(self) -> str:  # pragma: no cover - display helper
        """返回便于日志展示的 ``错误码: 说明`` 形式。"""
        return f"{self.error_code}: {self.message}"


def sanitize_filename(raw: str) -> str:
    """剥离目录路径与控制字符，得到可安全展示的文件名。

    参数:
        raw: 客户端上传的原始文件名，可能包含路径穿越片段。

    返回:
        仅保留末段名称、去除控制字符与首尾点号、截断到 128 字符的名称；
        空结果回退为 ``upload``。
    """
    normalized = _PATH_SEPARATORS.sub("/", raw or "")
    name = normalized.rsplit("/", 1)[-1]
    name = _CONTROL_CHARS.sub("", name)
    name = name.strip().strip(".").strip()
    if not name:
        return "upload"
    return name[:128]


def _signature_ok(extension: str, data: bytes) -> bool:
    """比对扩展名与文件头签名，防止伪装扩展名的载荷。

    参数:
        extension: 已归一化的小写扩展名。
        data: 文件字节，仅读取前若干 KB。

    返回:
        签名匹配（或该类型无需签名校验）时返回 ``True``。
    """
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
        # 文本类不得含 NUL 字节，避免二进制内容伪装成文本。
        return b"\x00" not in data[:4096]
    return True


def _looks_executable(data: bytes) -> bool:
    """识别常见可执行文件格式的文件头。

    参数:
        data: 文件字节，仅检查前 512 字节。

    返回:
        命中 PE / ELF / shebang / Java class 或 Mach-O 特征时返回 ``True``。
    """
    head = data[:512]
    return (
        head.startswith(b"MZ")           # Windows PE / EXE
        or head.startswith(b"\x7fELF")   # Linux ELF
        or head.startswith(b"#!")        # Shell / 脚本 shebang
        or head.startswith(b"\xca\xfe\xba\xbe")  # Java / Mach-O 胖二进制
    )


def validate_upload(
    raw_filename: str,
    data: bytes,
    settings: Settings,
    *,
    max_bytes: int | None = None,
) -> tuple[str, str]:
    """校验单个上传文件，返回净化后的文件名与扩展名。

    校验顺序为：文件名 → 扩展名白名单 → 空文件与大小上限 → 可执行文件
    → 文件头签名，尽早以最廉价的判断拒绝非法请求。

    参数:
        raw_filename: 客户端原始文件名。
        data: 文件字节。
        settings: 运行时配置，提供默认大小上限。
        max_bytes: 覆盖本次允许的最大字节数，批量场景可单独收紧。

    返回:
        ``(安全文件名, 小写扩展名)`` 二元组。

    抛出:
        WebError: 类型不支持、为空、超限、可执行或签名不匹配时抛出对应错误码。
    """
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
    """执行批量级别的文件数量与总字节数预算校验。

    参数:
        files: ``(原始文件名, 字节内容)`` 列表。
        settings: 运行时配置，提供数量与总大小上限。

    抛出:
        WebError: 空批次、文件过多或总大小超限时抛出对应错误码。
    """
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
