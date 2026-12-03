"""Tests for Milestone 4 Windows & Browser executor tools."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from babloo_desktop.executor import execute_desktop_action


def test_desktop_files_read_and_boundary_check() -> None:
    docs_dir = Path.home() / "Documents" / "BablooTestRead"
    docs_dir.mkdir(parents=True, exist_ok=True)
    f = docs_dir / "sample.txt"
    f.write_text("hello babloo", encoding="utf-8")
    try:
        res = execute_desktop_action("desktop.files.read", {"path": str(f)})
        assert res["executed"] is True
        assert res["verified"] is True
        assert res["evidence"]["content"] == "hello babloo"

        denied = execute_desktop_action("desktop.files.read", {"path": r"C:\Windows\System32\drivers\etc\hosts"})
        assert denied["executed"] is False
    finally:
        f.unlink(missing_ok=True)
        docs_dir.rmdir()


def test_desktop_browser_extract_refuses_captcha_and_403() -> None:
    fake_captcha = MagicMock(status_code=200, text="<html><div class='g-recaptcha'></div></html>")
    with patch("babloo_desktop.executor.httpx.get", return_value=fake_captcha):
        res = execute_desktop_action("desktop.browser.extract", {"url": "https://example.com"})
        assert res["executed"] is False
        assert "captcha" in res["message"].lower()

    fake_403 = MagicMock(status_code=403, text="Forbidden")
    with patch("babloo_desktop.executor.httpx.get", return_value=fake_403):
        res2 = execute_desktop_action("desktop.browser.extract", {"url": "https://example.com"})
        assert res2["executed"] is False
        assert "403" in res2["message"]
