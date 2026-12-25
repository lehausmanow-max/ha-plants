"""The app's Home Assistant files stay consistent, so a release can't ship half-done."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "plants"


def app_config():
    return yaml.safe_load((APP / "config.yaml").read_text(encoding="utf-8"))


def test_identity_never_changes():
    # Changing any of these gives Home Assistant a new, empty app.
    cfg = app_config()
    repo = yaml.safe_load((ROOT / "repository.yaml").read_text(encoding="utf-8"))
    assert cfg["slug"] == "plants"
    assert cfg["url"] == "https://github.com/lehausmanow-max/ha-plants"
    assert repo["url"] == cfg["url"]


def test_version_format():
    assert re.fullmatch(r"\d+\.\d+\.\d+", str(app_config()["version"]))


def test_changelog_has_current_version():
    # Home Assistant shows this entry in the update dialog.
    version = str(app_config()["version"])
    changelog = (APP / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## {version}\n" in changelog, f"Add a CHANGELOG entry for {version}"


def test_port_is_the_same_everywhere():
    cfg = app_config()
    assert cfg["ingress_port"] == 8100
    assert "[PORT:8100]" in cfg["watchdog"]
    assert "--port 8100" in (APP / "run.sh").read_text(encoding="utf-8")


def test_every_option_has_a_label():
    cfg = app_config()
    labels = yaml.safe_load((APP / "translations" / "en.yaml").read_text(encoding="utf-8"))["configuration"]
    assert set(cfg["schema"]) <= set(labels)


def test_claude_api_key_is_hidden_and_has_no_default():
    # The repo is public: the key is typed into Home Assistant, never shipped as a default.
    cfg = app_config()
    assert cfg["schema"]["claude_api_key"] == "password?"
    assert "claude_api_key" not in cfg["options"]


def test_python_pin_matches_ci():
    # CI's PYTHON_VERSION must match the base image (Alpine 3.24 ships Python 3.14).
    dockerfile = (APP / "Dockerfile").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "check.yml").read_text(encoding="utf-8")
    assert "ghcr.io/home-assistant/base:3.24-" in dockerfile
    assert 'PYTHON_VERSION: "3.14"' in workflow


def test_reminders_may_use_home_assistant_and_nothing_more():
    cfg = app_config()
    assert cfg["homeassistant_api"] is True
    assert not {"hassio_api", "hassio_role", "docker_api", "auth_api", "host_network", "full_access"} & set(cfg)
