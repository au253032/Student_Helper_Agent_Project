"""Tests for CLI console handling."""

from __future__ import annotations

import io
import sys

from main import configure_console


def test_configure_console_prevents_unicode_encode_crash() -> None:
    """A legacy cp1252 stdout must not crash when the model emits non-ASCII text."""
    buffer = io.BytesIO()
    legacy_stream = io.TextIOWrapper(buffer, encoding="cp1252")
    saved_stdout = sys.stdout
    sys.stdout = legacy_stream
    try:
        configure_console()
        print("emoji \U0001f60a and dash \u2014")
        legacy_stream.flush()
    finally:
        sys.stdout = saved_stdout

    written = buffer.getvalue().decode("utf-8")
    assert "emoji" in written
    assert "dash" in written
