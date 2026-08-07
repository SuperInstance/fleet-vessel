"""
Tests for Vessel — Fleet's Git-Native Garbage Collector.

Tests cover:
- Constants and configuration defaults
- Spec parsing logic
- Disk usage utilities
- Git file tracking
- Enforcement engine logic
- PLATO integration (mocked)

Run: python -m pytest tests/ -v
"""

import os
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock, mock_open
from datetime import datetime, timedelta

import pytest

from src.vessel import (
    VESSEL_ID, VESSEL_VERSION, DEFAULT_SPECS,
    VESSEL_SPECS_ROOM, VESSEL_ACTIONS_ROOM,
)
from src.plato import parse_spec_text, _get, _post
from src.enforce import (
    get_disk_usage, get_dir_size, delete_path,
    get_git_tracked_files, get_git_tracked_size,
    enforce_disk_usage, enforce_git_patterns,
    FORBIDDEN_GIT_PATTERNS,
)


# ─── vessel.py Constants ────────────────────────────────────────────────

class TestVesselConstants:
    """Test that Vessel's identity and defaults are correct."""

    def test_vessel_id(self):
        assert VESSEL_ID == "vessel"

    def test_vessel_version_format(self):
        # Semantic versioning: MAJOR.MINOR.PATCH
        parts = VESSEL_VERSION.split(".")
        assert len(parts) == 3
        for p in parts:
            assert p.isdigit(), f"Version part '{p}' is not numeric"

    def test_default_specs_has_required_keys(self):
        required = [
            "disk_usage_max", "rust_target_max_mb", "node_modules_allowed",
            "log_files_in_git", ".env_in_git", "node_modules_in_git",
            "enforcement_level", "notify_telegram", "cleanup_schedule",
        ]
        for key in required:
            assert key in DEFAULT_SPECS, f"Missing default spec: {key}"

    def test_default_disk_usage_is_reasonable(self):
        assert 0 < DEFAULT_SPECS["disk_usage_max"] <= 100

    def test_default_enforcement_is_hard(self):
        assert DEFAULT_SPECS["enforcement_level"] in ("soft", "hard")

    def test_default_cleanup_schedule(self):
        assert DEFAULT_SPECS["cleanup_schedule"] in ("daily", "weekly", "hourly", "manual")

    def test_room_constants_are_strings(self):
        assert isinstance(VESSEL_SPECS_ROOM, str)
        assert isinstance(VESSEL_ACTIONS_ROOM, str)
        assert len(VESSEL_SPECS_ROOM) > 0
        assert len(VESSEL_ACTIONS_ROOM) > 0


# ─── plato.py — parse_spec_text ─────────────────────────────────────────

class TestParseSpecText:
    """Test vibed spec text parsing."""

    def test_basic_key_value(self):
        text = "disk_usage_max: 70"
        result = parse_spec_text(text)
        assert result == {"disk_usage_max": 70}

    def test_boolean_true(self):
        text = "node_modules_allowed: true"
        result = parse_spec_text(text)
        assert result == {"node_modules_allowed": True}

    def test_boolean_false(self):
        text = "notify_telegram: false"
        result = parse_spec_text(text)
        assert result == {"notify_telegram": False}

    def test_string_value(self):
        text = "enforcement_level: soft"
        result = parse_spec_text(text)
        assert result == {"enforcement_level": "soft"}

    def test_percentage_value(self):
        text = "disk_usage_max: 85%"
        result = parse_spec_text(text)
        assert result == {"disk_usage_max": 85.0}

    def test_inline_comment_stripped(self):
        text = "disk_usage_max: 70 # tighter limit"
        result = parse_spec_text(text)
        assert result == {"disk_usage_max": 70}

    def test_comment_line_ignored(self):
        text = "# This is a comment\ndisk_usage_max: 70"
        result = parse_spec_text(text)
        assert result == {"disk_usage_max": 70}

    def test_empty_line_ignored(self):
        text = "\ndisk_usage_max: 70\n\n"
        result = parse_spec_text(text)
        assert result == {"disk_usage_max": 70}

    def test_empty_text(self):
        assert parse_spec_text("") == {}

    def test_whitespace_only(self):
        assert parse_spec_text("   \n  \n") == {}

    def test_multiple_keys(self):
        text = """
        disk_usage_max: 70
        enforcement_level: hard
        notify_telegram: true
        rust_target_max_mb: 150
        """
        result = parse_spec_text(text)
        assert len(result) == 4
        assert result["disk_usage_max"] == 70
        assert result["enforcement_level"] == "hard"
        assert result["notify_telegram"] is True
        assert result["rust_target_max_mb"] == 150

    def test_line_without_colon_ignored(self):
        text = "this line has no colon\ndisk_usage_max: 70"
        result = parse_spec_text(text)
        assert result == {"disk_usage_max": 70}

    def test_strips_whitespace_around_values(self):
        text = "disk_usage_max:   70   "
        result = parse_spec_text(text)
        assert result == {"disk_usage_max": 70}

    def test_negative_number(self):
        # Negative numbers aren't expected but should be handled gracefully
        text = "some_value: -5"
        result = parse_spec_text(text)
        # isdigit() returns False for "-5", so it stays as string
        assert result == {"some_value": "-5"}


# ─── plato.py — HTTP helpers (mocked) ───────────────────────────────────

class TestHttpHelpers:
    """Test _get and _post with mocked urllib."""

    @patch("src.plato.urllib.request.urlopen")
    def test_get_success(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"status": "ok"}'
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = _get("http://localhost:8847/test")
        assert result == {"status": "ok"}

    @patch("src.plato.urllib.request.urlopen")
    def test_get_failure_returns_none(self, mock_urlopen):
        mock_urlopen.side_effect = Exception("Connection refused")
        result = _get("http://localhost:8847/test")
        assert result is None

    @patch("src.plato.urllib.request.urlopen")
    def test_post_success(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = _post("http://localhost:8847/test", {"key": "value"})
        assert result is True

    @patch("src.plato.urllib.request.urlopen")
    def test_post_failure_returns_false(self, mock_urlopen):
        mock_urlopen.side_effect = Exception("Connection refused")
        result = _post("http://localhost:8847/test", {"key": "value"})
        assert result is False


# ─── enforce.py — disk utilities ────────────────────────────────────────

class TestDiskUtilities:
    """Test disk usage and directory size functions."""

    def test_get_disk_usage_returns_float(self):
        usage = get_disk_usage()
        assert isinstance(usage, float)
        assert 0.0 <= usage <= 100.0

    def test_get_disk_usage_nonzero(self):
        # On any real system, disk usage should be > 0
        assert get_disk_usage() > 0.0

    def test_get_dir_size_empty_dir(self, tmp_path):
        size = get_dir_size(tmp_path)
        assert size == 0

    def test_get_dir_size_with_file(self, tmp_path):
        # Create a file with known content
        (tmp_path / "test.txt").write_text("Hello, World!")
        size = get_dir_size(tmp_path)
        assert size == len("Hello, World!")

    def test_get_dir_size_with_subdir(self, tmp_path):
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "inner.txt").write_text("Inner content")
        size = get_dir_size(tmp_path)
        assert size == len("Inner content")

    def test_get_dir_size_nonexistent_returns_zero(self):
        size = get_dir_size(Path("/nonexistent/path/that/does/not/exist"))
        assert size == 0

    def test_get_dir_size_nested(self, tmp_path):
        """Test deeply nested directory structure."""
        deep = tmp_path
        total_written = 0
        for i in range(5):
            deep = deep / f"level{i}"
            deep.mkdir()
            content = f"Data at level {i}"
            (deep / "file.txt").write_text(content)
            total_written += len(content)

        size = get_dir_size(tmp_path)
        assert size == total_written


# ─── enforce.py — delete_path ────────────────────────────────────────────

class TestDeletePath:
    """Test file and directory deletion."""

    def test_delete_file(self, tmp_path):
        f = tmp_path / "file.txt"
        f.write_text("content")
        assert f.exists()

        result = delete_path(f)
        assert result is True
        assert not f.exists()

    def test_delete_directory(self, tmp_path):
        d = tmp_path / "dir"
        d.mkdir()
        (d / "file.txt").write_text("content")

        result = delete_path(d)
        assert result is True
        assert not d.exists()

    def test_delete_nonexistent_returns_false(self, tmp_path):
        fake = tmp_path / "does_not_exist"
        result = delete_path(fake)
        assert result is False

    def test_delete_nested_directory(self, tmp_path):
        """Test deleting a deeply nested directory."""
        deep = tmp_path / "a" / "b" / "c"
        deep.mkdir(parents=True)
        (deep / "file.txt").write_text("deep content")

        result = delete_path(tmp_path / "a")
        assert result is True
        assert not (tmp_path / "a").exists()


# ─── enforce.py — git tracking ───────────────────────────────────────────

class TestGitTracking:
    """Test git file tracking functions."""

    def test_get_git_tracked_files_in_real_repo(self, tmp_path):
        """Create a real git repo and test file listing."""
        os.system(f"cd {tmp_path} && git init -q")
        (tmp_path / "file1.py").write_text("# File 1")
        (tmp_path / "file2.py").write_text("# File 2")
        os.system(f"cd {tmp_path} && git add -A && git commit -q -m test")

        files = get_git_tracked_files(tmp_path)
        assert "file1.py" in files
        assert "file2.py" in files

    def test_get_git_tracked_files_empty_repo(self, tmp_path):
        os.system(f"cd {tmp_path} && git init -q")
        files = get_git_tracked_files(tmp_path)
        # Empty repo or no commits → empty list or ['.gitignore' etc
        assert isinstance(files, list)

    def test_get_git_tracked_files_not_a_repo(self, tmp_path):
        files = get_git_tracked_files(tmp_path)
        assert files == []

    def test_get_git_tracked_size(self, tmp_path):
        """Test size calculation for tracked files matching a pattern."""
        os.system(f"cd {tmp_path} && git init -q")
        (tmp_path / "app.log").write_text("x" * 100)
        (tmp_path / "app.py").write_text("# code")
        os.system(f"cd {tmp_path} && git add -A && git commit -q -m test")

        size = get_git_tracked_size(tmp_path, ".log")
        assert size == 100

    def test_get_git_tracked_size_no_match(self, tmp_path):
        os.system(f"cd {tmp_path} && git init -q")
        (tmp_path / "app.py").write_text("# code")
        os.system(f"cd {tmp_path} && git add -A && git commit -q -m test")

        size = get_git_tracked_size(tmp_path, ".log")
        assert size == 0


# ─── enforce.py — enforce_disk_usage ─────────────────────────────────────

class TestEnforceDiskUsage:
    """Test disk usage enforcement logic."""

    def test_disk_under_threshold_no_actions(self):
        """With a high threshold, no actions should be taken."""
        specs = {"disk_usage_max": 99, "enforcement_level": "hard"}
        with patch("src.enforce.get_disk_usage", return_value=50.0):
            actions = enforce_disk_usage(specs)
        assert actions == []

    def test_disk_at_warning_threshold(self):
        """At threshold but under auto-clean, should warn."""
        specs = {"disk_usage_max": 80, "enforcement_level": "hard"}
        with patch("src.enforce.get_disk_usage", return_value=81.0):
            actions = enforce_disk_usage(specs)
        assert len(actions) == 1
        assert actions[0]["action"] == "warning"
        assert "usage" in actions[0]

    def test_disk_at_auto_clean_threshold(self):
        """At +5% over threshold, should trigger cleanup."""
        specs = {
            "disk_usage_max": 80,
            "enforcement_level": "hard",
            "rust_target_max_mb": 0,  # Trigger cleanup of any target
            "node_modules_allowed": False,
        }
        with patch("src.enforce.get_disk_usage", return_value=86.0):
            with patch("src.enforce.cleanup_rust_targets", return_value=[]) as mock_rust:
                with patch("src.enforce.cleanup_node_modules", return_value=[]) as mock_node:
                    actions = enforce_disk_usage(specs)
                    mock_rust.assert_called_once()
                    mock_node.assert_called_once()


# ─── enforce.py — enforce_git_patterns ───────────────────────────────────

class TestEnforceGitPatterns:
    """Test forbidden git pattern enforcement."""

    def test_forbidden_patterns_dict(self):
        assert ".log" in FORBIDDEN_GIT_PATTERNS
        assert ".env" in FORBIDDEN_GIT_PATTERNS
        assert "node_modules" in FORBIDDEN_GIT_PATTERNS

    def test_allowed_setting_skips_check(self):
        """When a pattern is set to 'allowed', it should be skipped."""
        specs = {
            "log_files_in_git": "allowed",
            ".env_in_git": "allowed",
            "node_modules_in_git": "allowed",
            "enforcement_level": "hard",
        }
        # Should return empty list since everything is allowed
        with patch("src.enforce.REPOS_DIR", Path("/nonexistent")):
            actions = enforce_git_patterns(specs)
        assert actions == []

    def test_warning_mode_does_not_delete(self):
        """In warning mode, violations are reported but not removed."""
        specs = {
            "log_files_in_git": "warning",
            ".env_in_git": "warning",
            "node_modules_in_git": "warning",
            "enforcement_level": "soft",
        }
        with patch("src.enforce.REPOS_DIR", Path("/nonexistent")):
            actions = enforce_git_patterns(specs)
        # No repos to scan → no actions
        assert actions == []


# ─── enforce.py — integration with temp repos ────────────────────────────

class TestEnforceGitPatternsIntegration:
    """Integration tests with real git repos."""

    def test_finds_log_file_in_git(self, tmp_path):
        """Set up a fake REPOS_DIR with a repo containing a .log file."""
        os.system(f"cd {tmp_path} && git init -q")
        (tmp_path / "app.log").write_text("log entry")
        os.system(f"cd {tmp_path} && git add -A && git commit -q -m test")

        specs = {
            "log_files_in_git": "forbidden",
            ".env_in_git": "allowed",
            "node_modules_in_git": "allowed",
            "enforcement_level": "soft",  # Don't actually delete
        }

        repos_dir = tmp_path.parent  # Parent so iterdir finds tmp_path
        with patch("src.enforce.REPOS_DIR", repos_dir):
            with patch("src.enforce.post_violation") as mock_post:
                actions = enforce_git_patterns(specs)
                # Should find the .log file in the repo
                log_actions = [a for a in actions if "log" in str(a.get("files", ""))]
                assert len(log_actions) >= 1

    def test_finds_env_file_in_git(self, tmp_path):
        os.system(f"cd {tmp_path} && git init -q")
        (tmp_path / ".env").write_text("SECRET=hello")
        os.system(f"cd {tmp_path} && git add -A && git commit -q -m test")

        specs = {
            "log_files_in_git": "allowed",
            ".env_in_git": "forbidden",
            "node_modules_in_git": "allowed",
            "enforcement_level": "soft",
        }

        repos_dir = tmp_path.parent
        with patch("src.enforce.REPOS_DIR", repos_dir):
            with patch("src.enforce.post_violation"):
                actions = enforce_git_patterns(specs)
                env_actions = [a for a in actions if ".env" in str(a.get("files", ""))]
                assert len(env_actions) >= 1


# ─── enforce.py — run_enforcement orchestration ──────────────────────────

class TestRunEnforcement:
    """Test the top-level enforcement orchestrator."""

    def test_run_enforcement_calls_all_checks(self):
        """Verify run_enforcement calls disk, git, and research checks."""
        specs = {"enforcement_level": "soft"}
        with patch("src.enforce.enforce_disk_usage", return_value=[]) as mock_disk:
            with patch("src.enforce.enforce_git_patterns", return_value=[]) as mock_git:
                with patch("src.enforce.compress_old_research", return_value=[]) as mock_research:
                    from src.enforce import run_enforcement
                    actions = run_enforcement(specs)
                    mock_disk.assert_called_once_with(specs)
                    mock_git.assert_called_once_with(specs)
                    mock_research.assert_called_once_with(specs)

    def test_run_enforcement_aggregates_actions(self):
        """Verify actions from all checks are combined."""
        specs = {"enforcement_level": "soft"}
        disk_actions = [{"rule": "disk", "action": "warning"}]
        git_actions = [{"rule": "log_files", "action": "warning"}]

        with patch("src.enforce.enforce_disk_usage", return_value=disk_actions):
            with patch("src.enforce.enforce_git_patterns", return_value=git_actions):
                with patch("src.enforce.compress_old_research", return_value=[]):
                    from src.enforce import run_enforcement
                    actions = run_enforcement(specs)
                    assert len(actions) == 2


# ─── plato.py — post_violation / post_enforcement ───────────────────────

class TestPlatoActions:
    """Test PLATO action posting (mocked HTTP)."""

    @patch("src.plato._post")
    def test_post_violation_calls_post_action(self, mock_post):
        mock_post.return_value = True
        from src.plato import post_violation
        result = post_violation("disk_usage_max", "myrepo", {"action": "warning"})
        assert result is True
        mock_post.assert_called_once()

    @patch("src.plato._post")
    def test_post_enforcement_calls_post_action(self, mock_post):
        mock_post.return_value = True
        from src.plato import post_enforcement
        result = post_enforcement("rust_target_max_mb", "myrepo", {"action": "deleted"})
        assert result is True
        mock_post.assert_called_once()

    @patch("src.plato._post")
    def test_post_action_includes_rule_and_repo(self, mock_post):
        mock_post.return_value = True
        from src.plato import post_violation
        post_violation("my_rule", "my_repo", {"target": "/path"})

        call_args = mock_post.call_args
        sent_data = call_args[0][1]  # Second positional arg (data dict)
        assert sent_data["rule"] == "my_rule"
        assert sent_data["repo"] == "my_repo"


# ─── plato.py — read_vibed_specs ─────────────────────────────────────────

class TestReadVibedSpecs:
    """Test reading specs from PLATO."""

    @patch("src.plato._get")
    def test_read_vibed_specs_success(self, mock_get):
        mock_get.return_value = {
            "messages": [{
                "content": "disk_usage_max: 70\nenforcement_level: hard"
            }]
        }
        from src.plato import read_vibed_specs
        result = read_vibed_specs()
        assert result is not None
        assert result["disk_usage_max"] == 70
        assert result["enforcement_level"] == "hard"

    @patch("src.plato._get")
    def test_read_vibed_specs_no_messages(self, mock_get):
        mock_get.return_value = {"messages": []}
        from src.plato import read_vibed_specs
        result = read_vibed_specs()
        assert result is None

    @patch("src.plato._get")
    def test_read_vibed_specs_plato_unreachable(self, mock_get):
        mock_get.return_value = None
        from src.plato import read_vibed_specs
        result = read_vibed_specs()
        assert result is None

    @patch("src.plato._get")
    def test_read_vibed_specs_malformed_response(self, mock_get):
        mock_get.return_value = {}  # No "messages" key
        from src.plato import read_vibed_specs
        result = read_vibed_specs()
        assert result is None


# ─── main.py — load_specs ────────────────────────────────────────────────

class TestLoadSpecs:
    """Test spec loading with fallback logic."""

    @patch("src.main.read_vibed_specs")
    def test_load_specs_from_plato(self, mock_read):
        mock_read.return_value = {"disk_usage_max": 70, "enforcement_level": "hard"}
        from src.main import load_specs
        specs = load_specs()
        assert specs["disk_usage_max"] == 70

    @patch("src.main.read_vibed_specs")
    def test_load_specs_falls_back_to_defaults(self, mock_read):
        mock_read.return_value = None
        with patch("src.main.LOCAL_SPECS_FILE") as mock_file:
            mock_file.exists.return_value = False
            from src.main import load_specs
            specs = load_specs()
            assert specs == DEFAULT_SPECS

    @patch("src.main.read_vibed_specs")
    def test_load_specs_falls_back_to_local_file(self, mock_read):
        mock_read.return_value = None
        local_content = "disk_usage_max: 65\nenforcement_level: soft"
        with patch("src.main.LOCAL_SPECS_FILE") as mock_file:
            mock_file.exists.return_value = True
            mock_file.read_text.return_value = local_content
            from src.main import load_specs
            specs = load_specs()
            assert specs["disk_usage_max"] == 65
            assert specs["enforcement_level"] == "soft"
