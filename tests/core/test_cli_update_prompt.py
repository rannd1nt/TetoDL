"""Tests for Windows binary self-updater and CLI yt-dlp update prompt."""

from __future__ import annotations

import platform
import sys
from unittest.mock import MagicMock

import pytest

from tetodl.core.maintenance import _spawn_updater
from tetodl.ui.bootstrap import prompt_cli_ytdlp_update


class TestWindowsSpawnUpdater:
    def test_windows_updater_uses_retry_loop_and_shell_false(self, tmp_path, mocker):
        old_exe = tmp_path / "TetoDL" / "tetodl.exe"
        old_exe.parent.mkdir(parents=True)
        old_exe.write_bytes(b"old")

        new_dir = tmp_path / "dl"
        new_dir.mkdir()
        new_exe = new_dir / "tetodl.exe"
        new_exe.write_bytes(b"new")

        mocker.patch.object(platform, "system", return_value="Windows")
        mock_popen = mocker.patch("tetodl.core.maintenance.subprocess.Popen")

        with pytest.raises(SystemExit) as exc:
            _spawn_updater(str(old_exe), str(new_exe))
        assert exc.value.code == 0

        bat_path = old_exe.with_suffix(".update.bat")
        assert bat_path.exists()
        bat_text = bat_path.read_text(encoding="utf-8")
        assert "ping -n 2 127.0.0.1" in bat_text
        assert "timeout" not in bat_text
        assert f'move /y "{new_exe}" "{old_exe}"' in bat_text
        assert f'rmdir /q "{new_dir}"' in bat_text

        mock_popen.assert_called_once()
        args, kwargs = mock_popen.call_args
        assert args[0] == ["cmd.exe", "/c", str(bat_path)]
        assert kwargs.get("shell") is False


class TestCliYtdlpUpdatePrompt:
    def test_skips_when_non_tty(self, monkeypatch, mocker):
        monkeypatch.delenv("TETODL_CI", raising=False)
        monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
        mock_update = mocker.patch("tetodl.ui.bootstrap._perform_ytdlp_upgrade")

        prompt_cli_ytdlp_update(("2025.01.01", "2026.01.01"))
        mock_update.assert_not_called()

    def test_skips_when_ci_env_set(self, monkeypatch, mocker):
        monkeypatch.setenv("TETODL_CI", "1")
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
        mock_update = mocker.patch("tetodl.ui.bootstrap._perform_ytdlp_upgrade")

        prompt_cli_ytdlp_update(("2025.01.01", "2026.01.01"))
        mock_update.assert_not_called()

    def test_select_yes_triggers_update_ytdlp(self, monkeypatch, mocker):
        monkeypatch.delenv("TETODL_CI", raising=False)
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
        mocker.patch("tetodl.ui.bootstrap.env.get", return_value=False)

        mock_ask = MagicMock()
        mock_ask.ask.return_value = "yes"
        mocker.patch("questionary.select", return_value=mock_ask)
        mock_update = mocker.patch("tetodl.ui.bootstrap._perform_ytdlp_upgrade", return_value=True)

        prompt_cli_ytdlp_update(("2025.01.01", "2026.01.01"))
        mock_update.assert_called_once()

    def test_select_later_skips_update_ytdlp(self, monkeypatch, mocker):
        monkeypatch.delenv("TETODL_CI", raising=False)
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
        mocker.patch("tetodl.ui.bootstrap.env.get", return_value=False)

        mock_ask = MagicMock()
        mock_ask.ask.return_value = "later"
        mocker.patch("questionary.select", return_value=mock_ask)
        mock_update = mocker.patch("tetodl.ui.bootstrap._perform_ytdlp_upgrade")

        prompt_cli_ytdlp_update(("2025.01.01", "2026.01.01"))
        mock_update.assert_not_called()
