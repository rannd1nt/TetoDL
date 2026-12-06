"""Tests for Env ffmpeg path resolution and stale cache invalidation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from tetodl.core.domain.env import Env, _EnvData
from tetodl.core.domain.models import AppConfig, PipelineContext
from tetodl.core.pipeline.stages.download import DownloadStep


class TestEnvFfmpegResolution:
    def test_resolve_ffmpeg_cmd_windows_binary_prefers_meipass(self, tmp_path, monkeypatch):
        new_meipass = tmp_path / "_MEI_NEW"
        new_meipass.mkdir()
        new_ffmpeg = new_meipass / "ffmpeg.exe"
        new_ffmpeg.write_bytes(b"fake-ffmpeg")

        monkeypatch.setattr(sys, "_MEIPASS", str(new_meipass), raising=False)
        monkeypatch.setattr(sys, "executable", str(tmp_path / "bin" / "tetodl.exe"))

        resolved = Env._resolve_ffmpeg_cmd(is_termux=False, is_windows=True, is_binary=True)
        assert resolved == str(new_ffmpeg)

    def test_binary_mode_refreshes_stale_cached_ffmpeg_cmd(self, tmp_path, monkeypatch):
        cfg_dir = tmp_path / "TetoDL"
        cfg_dir.mkdir(parents=True)
        stale_ffmpeg = tmp_path / "_MEI_OLD" / "ffmpeg"

        cache_file = cfg_dir / "env.cache.json"
        cached = _EnvData(
            is_windows=False,
            is_binary=True,
            config_dir=str(cfg_dir),
            data_dir=str(tmp_path / "data"),
            cache_dir=str(tmp_path / "cache"),
            temp_dir=str(tmp_path / "temp"),
            base_path=str(tmp_path / "dl"),
            ffmpeg_cmd=str(stale_ffmpeg),
            default_music_root=str(tmp_path / "dl" / "music"),
            default_video_root=str(tmp_path / "dl" / "videos"),
        )
        cache_file.write_text(json.dumps(cached.__dict__))

        real_ffmpeg = tmp_path / "bin" / "ffmpeg"
        real_ffmpeg.parent.mkdir(parents=True)
        real_ffmpeg.write_bytes(b"fake")

        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        monkeypatch.setattr(sys, "frozen", True, raising=False)
        monkeypatch.setattr(
            "tetodl.core.domain.env.shutil.which",
            lambda cmd: str(real_ffmpeg) if cmd == "ffmpeg" else None,
        )

        instance = Env()
        assert instance.get("ffmpeg_cmd") == str(real_ffmpeg)

    def test_stale_non_binary_cached_ffmpeg_path_is_re_resolved(self, tmp_path, monkeypatch):
        cfg_dir = tmp_path / "TetoDL"
        cfg_dir.mkdir(parents=True)
        cache_file = cfg_dir / "env.cache.json"
        cached = _EnvData(
            is_windows=False,
            is_binary=False,
            config_dir=str(cfg_dir),
            data_dir=str(tmp_path / "data"),
            cache_dir=str(tmp_path / "cache"),
            temp_dir=str(tmp_path / "temp"),
            base_path=str(tmp_path / "dl"),
            ffmpeg_cmd=str(tmp_path / "deleted" / "ffmpeg"),
            default_music_root=str(tmp_path / "dl" / "music"),
            default_video_root=str(tmp_path / "dl" / "videos"),
        )
        cache_file.write_text(json.dumps(cached.__dict__))

        real_ffmpeg = tmp_path / "bin" / "ffmpeg"
        real_ffmpeg.parent.mkdir(parents=True)
        real_ffmpeg.write_bytes(b"fake")

        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        monkeypatch.setattr(sys, "frozen", False, raising=False)
        monkeypatch.setattr(
            "tetodl.core.domain.env.shutil.which",
            lambda cmd: str(real_ffmpeg) if cmd == "ffmpeg" else None,
        )

        instance = Env()
        assert instance.get("ffmpeg_cmd") == str(real_ffmpeg)


class TestDownloadStepFfmpegLocation:
    def test_video_opts_returns_none_when_ffmpeg_cmd_missing_on_disk(self, monkeypatch):
        monkeypatch.setattr(
            "tetodl.core.pipeline.stages.download.env.get",
            lambda k: "ffmpeg" if k == "ffmpeg_cmd" else "",
        )
        monkeypatch.setattr("tetodl.core.pipeline.stages.download.shutil.which", lambda _: None)

        step = DownloadStep()
        ctx = PipelineContext(url="https://youtu.be/abc", media_type="video", target_dir="/tmp", config=AppConfig())
        opts = step._video_opts(ctx)
        assert opts["ffmpeg_location"] is None

    def test_video_opts_uses_existing_ffmpeg_path(self, tmp_path, monkeypatch):
        ffmpeg_bin = Path(tmp_path) / "ffmpeg.exe"
        ffmpeg_bin.write_bytes(b"fake")
        monkeypatch.setattr(
            "tetodl.core.pipeline.stages.download.env.get",
            lambda k: str(ffmpeg_bin) if k == "ffmpeg_cmd" else "",
        )

        step = DownloadStep()
        ctx = PipelineContext(url="https://youtu.be/abc", media_type="video", target_dir="/tmp", config=AppConfig())
        opts = step._video_opts(ctx)
        assert opts["ffmpeg_location"] == str(ffmpeg_bin)
