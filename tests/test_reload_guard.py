import os

import pytest

from pdx_deploy import cli


@pytest.fixture
def mod(tmp_path, monkeypatch):
    """A dev mod in .dev-mods with one script value file and one trigger file. The deploy uses the
    Python sync, so no test starts robocopy or tasklist."""
    root = tmp_path / "mod" / ".dev-mods" / "Test Development"
    (root / ".metadata").mkdir(parents=True)
    for rel in ("in_game/common/script_values/values.txt", "in_game/common/scripted_triggers/triggers.txt"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("x = 1\n")
    monkeypatch.setattr(cli, "MANIFEST_DIR", tmp_path / "manifests")
    monkeypatch.setattr(cli, "_robocopy_tools", lambda mod_root, dst: None)
    monkeypatch.setattr(cli, "check_locks", lambda mod_root, dst: True)
    return root


def deployed(root):
    return root.parent.parent / "Test"


def test_a_running_game_blocks_a_script_value_change(mod, monkeypatch, capsys):
    monkeypatch.setattr(cli, "game_running", lambda: True)
    with pytest.raises(SystemExit) as e:
        cli.deploy(mod, skip_lint=True)
    assert e.value.code == 1
    out = capsys.readouterr().out
    assert "in_game/common/script_values/values.txt" in out and cli.RELOAD_HANG_MESSAGE in out
    assert not deployed(mod).exists()


def test_force_deploys_while_the_game_runs(mod, monkeypatch):
    monkeypatch.setattr(cli, "game_running", lambda: True)
    cli.deploy(mod, skip_lint=True, force=True)
    assert (deployed(mod) / "in_game/common/script_values/values.txt").is_file()


def test_a_deploy_without_script_value_changes_runs_while_the_game_runs(mod, monkeypatch):
    monkeypatch.setattr(cli, "game_running", lambda: False)
    cli.deploy(mod, skip_lint=True)
    trig = mod / "in_game/common/scripted_triggers/triggers.txt"
    trig.write_text("x = 2\n")
    # The rewrite keeps the size, and it can land in the same clock tick, so move the mtime past the first deploy.
    st = trig.stat()
    os.utime(trig, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    monkeypatch.setattr(cli, "game_running", lambda: True)
    cli.deploy(mod, skip_lint=True)
    assert (deployed(mod) / "in_game/common/scripted_triggers/triggers.txt").read_text() == "x = 2\n"


def test_a_removed_script_value_file_counts_as_a_change(mod, monkeypatch):
    monkeypatch.setattr(cli, "game_running", lambda: False)
    cli.deploy(mod, skip_lint=True)
    (mod / "in_game/common/script_values/values.txt").unlink()
    dst = deployed(mod)
    assert cli.reload_hang_changes(mod, dst, False, (), None) == {"in_game/common/script_values/values.txt"}
