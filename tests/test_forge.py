"""The decisions of staged-tools' workflows (.github/scripts/forge.py)."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))

import forge  # noqa: E402

EXAMPLE = ROOT / "tools" / "example"


def tool(tmp_path: Path, name: str = "my-tool") -> Path:
    """A copy of the example as ``name``."""
    target = tmp_path / "tools" / name
    shutil.copytree(EXAMPLE, target)
    manifest = target / "freva-tool.toml"
    manifest.write_text(
        manifest.read_text().replace('name = "example"', f'name = "{name}"')
    )
    return target


def test_changed_tools() -> None:
    assert forge.changed_tools(
        [
            "tools/a/freva-tool.toml",
            "tools/a/src/x.py",
            "tools/b/pixi.toml",
            "README.md",
            "tools/x",
        ]
    ) == ["a", "b"]


def test_the_example_is_valid() -> None:
    assert forge.validate(EXAMPLE) == []


def test_a_copy_is_valid(tmp_path: Path) -> None:
    assert forge.validate(tool(tmp_path)) == []


def test_rules(tmp_path: Path) -> None:
    bad = tool(tmp_path, "Bad Name")
    (bad / ".github").mkdir()
    (bad / "LICENSE").write_text("mine")
    (bad / "big.nc").write_bytes(b"0" * (forge.MAX_FILE_BYTES + 1))
    (bad / "pixi.toml").unlink()
    for test in (bad / "tests").glob("*.py"):
        test.unlink()
    problems = "\n".join(forge.validate(bad))
    for part in (
        "lower case",
        "pixi.toml is missing",
        ".github: comes from the template",
        "LICENSE: comes from the template",
        "big.nc is over 1 MB",
        "tests/ has no test_*.py",
    ):
        assert part in problems
    renamed = tool(tmp_path, "renamed")
    manifest = renamed / "freva-tool.toml"
    manifest.write_text(manifest.read_text().replace('"renamed"', '"other"', 1))
    assert "but the folder is 'renamed'" in "\n".join(forge.validate(renamed))
    assert "repository" in "\n".join(forge.validate(tool(tmp_path, "sample-data")))


@pytest.mark.parametrize(
    ("record", "message"),
    [
        ('license = "MIT"\n', "maintainers"),
        ('maintainers = []\nlicense = "MIT"\n', "maintainers"),
        ('maintainers = ["not a handle"]\nlicense = "MIT"\n', "not GitHub handles"),
        ('maintainers = ["jane"]\nlicense = "WTFPL"\n', "license must be"),
        ("maintainers = [\n", "forge.toml"),
    ],
)
def test_forge_record(tmp_path: Path, record: str, message: str) -> None:
    target = tool(tmp_path)
    (target / "forge.toml").write_text(record)
    assert any(message in p for p in forge.validate(target))


def test_ready(tmp_path: Path) -> None:
    tool(tmp_path, "b-tool")
    tool(tmp_path, "a-tool")
    shutil.copytree(EXAMPLE, tmp_path / "tools" / "example")
    assert forge.ready(tmp_path / "tools") == ["a-tool", "b-tool"]
    assert forge.ready(tmp_path / "none") == []


def test_answers(tmp_path: Path) -> None:
    target = tool(tmp_path)
    (target / "forge.toml").write_text(
        'maintainers = ["jane-doe", "bob"]\nlicense = "GPL-3.0-or-later"\n'
    )
    args = forge.answers(target)
    data = dict(a.split("=", 1) for a in args[1::2])
    assert set(args[::2]) == {"--data"}
    assert data["tool_name"] == "my-tool" and data["license"] == "gpl-3.0"
    assert data["maintainers"] == "jane-doe, bob"
    assert (
        data["author_name"] == "Your Name" and data["author_email"] == "you@example.org"
    )


def test_author() -> None:
    assert forge.author({"authors": ["Jane <j@x.org>"]}, "jd") == {
        "name": "Jane",
        "email": "j@x.org",
    }
    assert (
        forge.author({"authors": ["Jane"]}, "jd")["email"]
        == "jd@users.noreply.github.com"
    )
    assert forge.author({}, "jd")["name"] == "jd"


def test_info(tmp_path: Path) -> None:
    target = tool(tmp_path)
    assert forge.info(target, "name") == "my-tool"
    assert forge.info(target, "summary").startswith("Computes")
    assert forge.info(target, "maintainers") == "your-github-handle"
    with pytest.raises(forge.ForgeError):
        forge.info(target, "colour")


def test_main(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert forge.main(["validate", str(EXAMPLE)]) == 0
    assert forge.main(["answers", str(EXAMPLE)]) == 0
    assert "--data" in capsys.readouterr().out
    target = tool(tmp_path)
    (target / "forge.toml").unlink()
    assert forge.main(["validate", str(target)]) == 1
    assert "::error" in capsys.readouterr().err
    monkeypatch.chdir(tmp_path)
    assert forge.main(["ready"]) == 0
    assert json.loads(capsys.readouterr().out) == ["my-tool"]
    assert forge.main(["info", str(target), "name"]) == 0
    assert forge.main(["nonsense"]) == 2
    assert forge.main([]) == 2
    assert forge.main(["info"]) == 1


def test_changed_in_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "init", "-q", "-b", "main"], check=True)
    (tmp_path / "README.md").write_text("x")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "a"], check=True)
    tool(tmp_path, "new-tool")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "b"], check=True)
    assert forge.changed_tools(forge.git_changed("HEAD~1", "HEAD")) == ["new-tool"]
