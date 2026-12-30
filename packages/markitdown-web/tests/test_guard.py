import pytest

from markitdown_web.config import SETTINGS
from markitdown_web.converters.guard import (
    WebError,
    sanitize_filename,
    validate_batch,
    validate_upload,
)


def test_sanitize_filename():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("C:\\Users\\test\\..\\report.pdf") == "report.pdf"
    assert sanitize_filename("bad\x00name.txt") == "badname.txt"
    assert sanitize_filename("...") == "upload"
    assert len(sanitize_filename("a" * 300)) == 128


def test_validate_upload_accepts_text():
    name, ext = validate_upload("notes.md", b"# Hello\n", SETTINGS)
    assert (name, ext) == ("notes.md", ".md")


@pytest.mark.parametrize(
    "name,data,code",
    [
        ("virus.exe", b"MZ\x90\x00", "UNSUPPORTED_TYPE"),
        ("empty.txt", b"", "EMPTY_FILE"),
        ("fake.pdf", b"not a pdf", "CONTENT_MISMATCH"),
        ("evil.pdf", b"MZ\x90\x00" + b"%PDF-1.4", "EXECUTABLE_BLOCKED"),
        ("script.txt", b"#!/bin/sh\n", "EXECUTABLE_BLOCKED"),
    ],
)
def test_validate_upload_rejects(name, data, code):
    with pytest.raises(WebError) as exc:
        validate_upload(name, data, SETTINGS)
    assert exc.value.error_code == code


def test_validate_upload_size_limit():
    with pytest.raises(WebError) as exc:
        validate_upload("big.txt", b"x" * (SETTINGS.max_file_bytes + 1), SETTINGS)
    assert exc.value.error_code == "FILE_TOO_LARGE"


def test_validate_batch_limits():
    with pytest.raises(WebError) as exc:
        validate_batch([], SETTINGS)
    assert exc.value.error_code == "EMPTY_BATCH"

    many = [(f"{i}.txt", b"x") for i in range(SETTINGS.max_batch_files + 1)]
    with pytest.raises(WebError) as exc:
        validate_batch(many, SETTINGS)
    assert exc.value.error_code == "TOO_MANY_FILES"
