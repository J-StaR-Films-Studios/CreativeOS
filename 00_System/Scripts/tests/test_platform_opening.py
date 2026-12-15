"""Desktop integration must not turn completed file operations into failures."""

import argparse
import subprocess
from unittest.mock import Mock

import pytest

from cos import file_utils
from cos.commands import config_cmd, export, travel


@pytest.mark.parametrize("platform,opener", [("linux", "xdg-open"), ("darwin", "open")])
def test_open_folder_uses_platform_opener(monkeypatch, tmp_path, platform, opener):
    monkeypatch.setattr(file_utils.sys, "platform", platform)
    monkeypatch.setenv("DISPLAY", ":0")
    run = Mock()
    monkeypatch.setattr(file_utils.subprocess, "run", run)
    folder = tmp_path / "folder with spaces"

    assert file_utils.open_folder(str(folder))
    run.assert_called_once_with(
        [opener, str(folder)], check=True, capture_output=True, timeout=10
    )


def test_open_folder_preserves_windows_startfile(monkeypatch, tmp_path):
    monkeypatch.setattr(file_utils.sys, "platform", "win32")
    startfile = Mock()
    monkeypatch.setattr(file_utils.os, "startfile", startfile, raising=False)

    assert file_utils.open_folder(str(tmp_path))
    startfile.assert_called_once_with(str(tmp_path))


@pytest.mark.parametrize("display", ["DISPLAY", "WAYLAND_DISPLAY"])
def test_linux_accepts_desktop_sessions(monkeypatch, tmp_path, display):
    monkeypatch.setattr(file_utils.sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv(display, "session")
    monkeypatch.setattr(file_utils.subprocess, "run", Mock())

    assert file_utils.open_folder(str(tmp_path))


def test_headless_linux_prints_path_without_launching(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(file_utils.sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    run = Mock()
    monkeypatch.setattr(file_utils.subprocess, "run", run)

    assert not file_utils.open_folder(str(tmp_path))
    run.assert_not_called()
    assert "No desktop session" in capsys.readouterr().out


@pytest.mark.parametrize("error", [
    FileNotFoundError("xdg-open"),
    subprocess.CalledProcessError(3, "xdg-open"),
    subprocess.TimeoutExpired("xdg-open", 10),
])
def test_opener_failure_is_nonfatal(monkeypatch, tmp_path, error, capsys):
    monkeypatch.setattr(file_utils.sys, "platform", "linux")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(file_utils.subprocess, "run", Mock(side_effect=error))

    assert not file_utils.open_folder(str(tmp_path))
    assert "Could not open the file manager" in capsys.readouterr().out


def test_travel_copy_survives_unavailable_desktop(monkeypatch, tmp_path, capsys):
    projects = tmp_path / "projects"
    project = projects / "sample"
    project.mkdir(parents=True)
    (project / "notes.txt").write_text("keep this")
    shuttle = tmp_path / "shuttle"
    shuttle.mkdir()
    monkeypatch.setattr(travel, "PROJECTS_PATH", str(projects))
    monkeypatch.setattr(travel, "SHUTTLE_PATH", str(shuttle))
    monkeypatch.setattr(travel, "find_meta_in_cwd", lambda: ({"name": "Sample"}, str(project)))
    monkeypatch.setattr(travel.Confirm, "ask", lambda *args: True)
    monkeypatch.setattr(file_utils.sys, "platform", "linux")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(file_utils.subprocess, "run", Mock(side_effect=FileNotFoundError()))

    travel.cmd_travel(argparse.Namespace())

    destination = shuttle / "Projects" / "sample"
    assert (destination / "notes.txt").read_text() == "keep this"
    assert (destination / "_TRAVEL_LOG.txt").exists()
    assert "Copy failed" not in capsys.readouterr().out


def test_simple_export_works_headless(monkeypatch, tmp_path):
    monkeypatch.setattr(export, "get_export_month_path", lambda: str(tmp_path))
    monkeypatch.setattr(file_utils.sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    export.cmd_export(argparse.Namespace(simple=True))


@pytest.mark.skipif(config_cmd.os.name == "nt", reason="Unix editor command syntax")
@pytest.mark.parametrize("editor,expected", [(None, ["vi"]), ("code --wait", ["code", "--wait"])])
def test_config_edit_unix_editor(monkeypatch, tmp_path, editor, expected):
    config = tmp_path / "config.json"
    config.write_text("{}")
    monkeypatch.setattr(config_cmd, "CONFIG_PATH", str(config))
    monkeypatch.delenv("EDITOR", raising=False)
    monkeypatch.delenv("VISUAL", raising=False)
    if editor:
        monkeypatch.setenv("EDITOR", editor)
    run = Mock()
    monkeypatch.setattr(config_cmd.subprocess, "run", run)

    config_cmd.cmd_config_edit(argparse.Namespace())

    run.assert_called_once_with([*expected, str(config)], check=True)
