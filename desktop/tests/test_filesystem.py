"""Real Windows filesystem integration tests for BABLOO Desktop Agent."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from babloo_desktop.filesystem import (
    delete_path,
    get_approved_roots,
    list_directory,
    make_directory,
    open_path_with_shell,
    search_filesystem,
)


def test_real_windows_roots_include_drives_and_user_folders() -> None:
    roots = get_approved_roots()
    assert len(roots) > 0
    kinds = {r["kind"] for r in roots}
    assert "drive" in kinds
    assert any(r["path"].lower().startswith("c:\\") for r in roots if r["kind"] == "drive")


def test_real_mkdir_list_search_open_and_delete(tmp_path: Path) -> None:
    extra = (tmp_path,)
    folder = tmp_path / "BablooRealTest"

    # 1. mkdir
    mk_res = make_directory(str(folder), extra_roots=extra)
    assert mk_res["executed"] is True
    assert mk_res["verified"] is True
    assert folder.is_dir()

    # Duplicate mkdir rejected cleanly
    dup_res = make_directory(str(folder), extra_roots=extra)
    assert dup_res["executed"] is False
    assert dup_res["error_code"] == "already_exists"

    # Create real file inside folder
    sample_file = folder / "interview_notes.txt"
    sample_file.write_text("BABLOO real filesystem test", encoding="utf-8")

    # 2. list
    list_res = list_directory(str(folder), extra_roots=extra)
    assert list_res["executed"] is True
    names = [e["name"] for e in list_res["evidence"]["entries"]]
    assert names == ["interview_notes.txt"]

    # 3. search
    search_res = search_filesystem("interview", str(tmp_path), extra_roots=extra)
    assert search_res["executed"] is True
    found_paths = [e["path"] for e in search_res["evidence"]["results"]]
    assert str(sample_file.resolve()) in found_paths

    # 4. open (verify os.startfile is invoked with real canonical path)
    with patch("babloo_desktop.filesystem.os.startfile", create=True) as mock_start:
        open_res = open_path_with_shell(str(sample_file), extra_roots=extra)
    assert open_res["executed"] is True
    mock_start.assert_called_once_with(str(sample_file.resolve()))

    # 5. delete file then empty folder
    del_file = delete_path(str(sample_file), extra_roots=extra)
    assert del_file["executed"] is True
    assert not sample_file.exists()

    del_dir = delete_path(str(folder), extra_roots=extra)
    assert del_dir["executed"] is True
    assert not folder.exists()


def test_security_blocks_traversal_system_and_sensitive_paths(tmp_path: Path) -> None:
    extra = (tmp_path,)

    # Path traversal blocked
    trav = list_directory(str(tmp_path / ".." / "Windows"), extra_roots=extra)
    assert trav["executed"] is False
    assert trav["error_code"] == "access_denied"

    # Sensitive Windows directory blocked
    win_dir = list_directory(r"C:\Windows\System32", extra_roots=extra)
    assert win_dir["executed"] is False
    assert win_dir["error_code"] == "access_denied"

    # Sensitive credential file hidden and blocked
    env_file = tmp_path / ".env"
    env_file.write_text("SECRET=123", encoding="utf-8")
    listed = list_directory(str(tmp_path), extra_roots=extra)
    assert ".env" not in [e["name"] for e in listed["evidence"]["entries"]]
    opened = open_path_with_shell(str(env_file), extra_roots=extra)
    assert opened["executed"] is False
    assert opened["error_code"] == "access_denied"

    # Symbolic-link escape blocked
    fake_link = tmp_path / "escape_link"
    with patch.object(Path, "is_symlink", return_value=True):
        sym_res = list_directory(str(fake_link), extra_roots=extra)
    assert sym_res["executed"] is False
    assert sym_res["error_code"] == "access_denied"
