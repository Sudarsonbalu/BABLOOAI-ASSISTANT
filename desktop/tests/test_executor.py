"""Unit tests for BABLOO Windows Desktop executor (mocked OS calls)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from babloo_desktop.executor import execute_desktop_action


def test_open_youtube_uses_default_browser() -> None:
    with patch("babloo_desktop.executor.webbrowser.open", return_value=True) as mock_open:
        res = execute_desktop_action("desktop.app.launch", {"app_name": "youtube"})
    mock_open.assert_called_once_with("https://www.youtube.com", new=2)
    assert res["executed"] is True
    assert res["verified"] is True
    assert res["message"] == "YouTube opened successfully."


def test_open_calculator_uses_allowlisted_exe() -> None:
    fake_proc = MagicMock(pid=4321)
    with patch("babloo_desktop.executor.subprocess.Popen", return_value=fake_proc) as mock_popen:
        res = execute_desktop_action("desktop.app.launch", {"app_name": "calculator"})
    assert mock_popen.call_args.kwargs.get("shell") is False
    assert res["verified"] is True
    assert res["message"] == "Calculator opened successfully."


def test_unapproved_app_rejected() -> None:
    res = execute_desktop_action("desktop.app.launch", {"app_name": "cmd.exe /c dir"})
    assert res["executed"] is False
    assert res["verified"] is False


def test_folder_create_in_temp_dir(tmp_path) -> None:
    target = tmp_path / "BablooAgentFolder"
    with patch("babloo_desktop.executor._resolve_safe_user_path", return_value=target):
        res = execute_desktop_action("desktop.folder.create", {"path": str(target)})
    assert res["executed"] is True
    assert res["verified"] is True
    assert target.is_dir()


def test_browser_search_mocked_summary_and_browser() -> None:
    fake_summary = {
        "summary": "Python is a high-level programming language.",
        "results": [{"title": "Python Interview Q&A", "url": "https://example.com", "snippet": "Top questions"}],
    }
    with (
        patch("babloo_desktop.executor._fetch_wikipedia_or_duckduckgo_summary", return_value=fake_summary),
        patch("babloo_desktop.executor.webbrowser.open", return_value=True) as mock_open,
    ):
        res = execute_desktop_action(
            "desktop.browser.search",
            {"query": "Python interview questions", "open_browser": True},
        )
    mock_open.assert_called_once()
    assert res["executed"] is True
    assert res["verified"] is True
    assert "Python" in res["evidence"]["summary"]["summary"]


def test_clipboard_write_and_read_mocked() -> None:
    with patch("babloo_desktop.executor.subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="hello babloo")
        w_res = execute_desktop_action("desktop.clipboard.write", {"text": "hello babloo"})
        r_res = execute_desktop_action("desktop.clipboard.read", {})
    assert w_res["executed"] is True
    assert w_res["verified"] is True
    assert r_res["executed"] is True
    assert r_res["evidence"]["text"] == "hello babloo"


def test_media_control_mocked() -> None:
    with patch("babloo_desktop.executor.ctypes") as mock_ctypes:
        res = execute_desktop_action("desktop.media.control", {"operation": "play_pause"})
    assert res["executed"] is True
    assert res["verified"] is True
    assert mock_ctypes.windll.user32.keybd_event.call_count == 2


def test_open_file_explorer_uses_explorer_exe() -> None:
    fake_proc = MagicMock(pid=9876)
    with patch("babloo_desktop.executor.subprocess.Popen", return_value=fake_proc) as mock_popen:
        res = execute_desktop_action("desktop.app.launch", {"app_name": "file explorer"})
    mock_popen.assert_called_once()
    assert mock_popen.call_args.args[0][0].lower().endswith("explorer.exe")
    assert res["executed"] is True
    assert res["verified"] is True


def test_youtube_search_and_play_mocked() -> None:
    fake_videos = [{"video_id": "abc123xyz", "title": "Radhima Tamil Song"}]
    with (
        patch("babloo_desktop.executor._fetch_youtube_top_videos", return_value=fake_videos),
        patch("babloo_desktop.executor.webbrowser.open", return_value=True) as mock_open,
    ):
        search_res = execute_desktop_action("desktop.youtube.search", {"query": "radhima tamil song"})
        play_res = execute_desktop_action(
            "desktop.youtube.play",
            {
                "query": "radhima tamil song",
                "video_id": search_res["evidence"]["top_video_id"],
                "video_title": search_res["evidence"]["top_video_title"],
            },
        )
    assert search_res["executed"] is True
    assert search_res["evidence"]["top_video_id"] == "abc123xyz"
    assert play_res["executed"] is True
    assert play_res["verified"] is True
    assert "abc123xyz" in mock_open.call_args_list[1].args[0]

    # Honest failure when no unambiguous video_id is available
    no_vid = execute_desktop_action("desktop.youtube.play", {"query": "radhima", "video_id": ""})
    assert no_vid["executed"] is False
    assert no_vid["verified"] is False
