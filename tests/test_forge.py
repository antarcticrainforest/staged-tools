"""The decisions of staged-tools' workflows (.github/scripts/forge.py)."""

import json
import re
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
        ("maintainers = [\n", ".freva-forge.toml"),
    ],
)
def test_forge_record(tmp_path: Path, record: str, message: str) -> None:
    target = tool(tmp_path)
    (target / ".freva-forge.toml").write_text(record)
    assert any(message in p for p in forge.validate(target))


def test_ready(tmp_path: Path) -> None:
    tool(tmp_path, "b-tool")
    tool(tmp_path, "a-tool")
    shutil.copytree(EXAMPLE, tmp_path / "tools" / "example")
    assert forge.ready(tmp_path / "tools") == ["a-tool", "b-tool"]
    assert forge.ready(tmp_path / "none") == []


def test_answers(tmp_path: Path) -> None:
    target = tool(tmp_path)
    (target / ".freva-forge.toml").write_text(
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
    (target / ".freva-forge.toml").unlink()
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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("@freva-forge-admin, please rerender", "rerender"),
        ("Hi!\n\n@Freva-Forge-Admin please UPDATE the lock file", "update"),
        ("@freva-forge-admin,please check", None),
        ("@freva-forge-admin, please rerenderize", None),
        ("@freva-forge-admin, please delete everything", None),
        ("please rerender", None),
        (
            "@freva-forge-admin, please check\n@freva-forge-admin, please update",
            "check",
        ),
        (
            "@freva-forge-admin, please run a bot command\n### Command\n\nupdate\n\n"
            "### Why (optional)\n\n_No response_",
            "update",
        ),
        ("### Command\n\nupdate", None),
        ("@freva-forge-admin, please run a bot command\n### Command\n\nupdates", None),
    ],
)
def test_command(text: str, expected: str | None) -> None:
    assert forge.command(text) == expected


def conda(name: str, version: str) -> dict[str, str]:
    return {
        "conda": f"https://conda.anaconda.org/conda-forge/noarch/{name}-{version}-py_0.conda"
    }


def test_lock_changes() -> None:
    report = {
        "version": 1,
        "environment": {
            "default": {
                "linux-64": [
                    {
                        "name": "tomli",
                        "before": conda("tomli", "2.0.2"),
                        "after": conda("tomli", "2.5.0"),
                    },
                    {"name": "new", "after": conda("new", "1.0")},
                ],
                "osx-arm64": [
                    {
                        "name": "tomli",
                        "before": conda("tomli", "2.0.2"),
                        "after": conda("tomli", "2.5.0"),
                    },
                ],
            },
            "test": {
                "linux-64": [
                    {
                        "name": "freva-tool",
                        "before": {
                            "pypi": "git+https://github.com/x/y.git?rev=1#1",
                            "version": "2612.0.0",
                        },
                        "after": {
                            "pypi": "https://files/freva_tool-2612.1.0-py3-none-any.whl"
                        },
                    },
                    {"name": "gone", "before": conda("gone", "0.1")},
                ]
            },
        },
    }
    table = forge.lock_changes(report).splitlines()
    assert table[2:] == [
        "| default | new | \u2014 | 1.0 | linux-64 |",
        "| default | tomli | 2.0.2 | 2.5.0 | linux-64, osx-arm64 |",
        "| test | freva-tool | 2612.0.0 | 2612.1.0 | linux-64 |",
        "| test | gone | 0.1 | \u2014 | linux-64 |",
    ]
    assert (
        forge.lock_changes({"version": 1, "environment": {}}) == "No package changed."
    )


def test_main_reads_stdin(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    monkeypatch.setattr(sys, "stdin", io.StringIO("@freva-forge-admin, please update"))
    assert forge.main(["command"]) == 0
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert forge.main(["lock-changes"]) == 0
    assert capsys.readouterr().out == "update\nNo package changed.\n"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("@freva-forge-admin, please automerge", "automerge"),
        ("@freva-forge-admin, please rerender and automerge", "rerender-automerge"),
        ("@freva-forge-admin, please Rerender  and\nautomerge", "rerender-automerge"),
        ("@freva-forge-admin, please update and automerge", "update"),
        (
            "@freva-forge-admin, please run a bot command\n### Command\n\n"
            "rerender and automerge\n",
            "rerender-automerge",
        ),
    ],
)
def test_automerge_commands(text: str, expected: str) -> None:
    assert forge.command(text) == expected


def test_not_mergeable() -> None:
    paths = [
        ".github/workflows/ci.yml",
        ".github/ISSUE_TEMPLATE/bot.yml",
        "LICENSE",
        ".copier-answers.yml",
        "pixi.lock",
        ".freva-forge.toml",
        "src/main.py",
        "freva-tool.toml",
        "pixi.toml",
        "LICENSE.txt",
        ".githubx/evil",
    ]
    assert forge.not_mergeable(paths) == [
        ".freva-forge.toml",
        "src/main.py",
        "freva-tool.toml",
        "pixi.toml",
        "LICENSE.txt",
        ".githubx/evil",
    ]


@pytest.mark.parametrize(
    ("runs", "state"),
    [
        ([], "pending"),
        ([{"status": "in_progress", "conclusion": None}], "pending"),
        (
            [
                {"status": "completed", "conclusion": "success"},
                {"status": "queued", "conclusion": None},
            ],
            "pending",
        ),
        (
            [
                {"status": "completed", "conclusion": "success"},
                {"status": "completed", "conclusion": "skipped"},
            ],
            "passed",
        ),
        (
            [
                {"status": "completed", "conclusion": "success"},
                {"status": "completed", "conclusion": "failure"},
            ],
            "failed",
        ),
        ([{"status": "completed", "conclusion": "cancelled"}], "failed"),
    ],
)
def test_checks_state(runs: list[dict[str, object]], state: str) -> None:
    assert forge.checks_state(runs) == state


def test_ruleset() -> None:
    rules = forge.ruleset(12345)
    assert rules["bypass_actors"] == [
        {"actor_id": 12345, "actor_type": "Integration", "bypass_mode": "pull_request"}
    ]
    kinds = [rule["type"] for rule in rules["rules"]]
    assert kinds == [
        "deletion",
        "non_fast_forward",
        "pull_request",
        "required_status_checks",
    ]


def test_main_automerge_helpers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    monkeypatch.setattr(sys, "stdin", io.StringIO("pixi.lock\n.github/x.yml\n"))
    assert forge.main(["template-only"]) == 0
    monkeypatch.setattr(sys, "stdin", io.StringIO("pixi.lock\nsrc/a.py\n"))
    assert forge.main(["template-only"]) == 1
    runs = '{"check_runs": [{"status": "completed", "conclusion": "success"}]}'
    monkeypatch.setattr(sys, "stdin", io.StringIO(runs))
    assert forge.main(["checks"]) == 0
    assert forge.main(["ruleset", "7"]) == 0
    assert forge.main(["ruleset", "seven"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[:3] == ["", "src/a.py", "passed"]
    assert json.loads(out[3])["bypass_actors"][0]["actor_id"] == 7


def test_bot_settings() -> None:
    assert forge.bot_settings({}) == forge.BOT_DEFAULTS
    settings = forge.bot_settings({"bot": {"automerge": True, "update": "weekly"}})
    assert settings == {"rerender": "auto", "automerge": True, "update": "weekly"}


@pytest.mark.parametrize(
    ("table", "message"),
    [
        ("bot = 1", "must be a table"),
        ("[bot]\nautomerge = 'yes'", "automerge = true or false"),
        ("[bot]\nupdate = 'daily'", '"request" or "weekly"'),
        ("[bot]\nrerender = 'never'", '"auto" or "request"'),
        ("[bot]\nmerge = true", "unknown [bot] settings: merge"),
    ],
)
def test_bad_bot_settings(tmp_path: Path, table: str, message: str) -> None:
    import tomllib

    with pytest.raises(forge.ForgeError, match=re.escape(message)):
        forge.bot_settings(tomllib.loads(table))
    folder = tool(tmp_path)
    record = (folder / ".freva-forge.toml").read_text()
    (folder / ".freva-forge.toml").write_text(record.split("[bot]")[0] + table + "\n")
    assert any(message in problem for problem in forge.validate(folder))


def test_plan() -> None:
    records = {
        "plain": 'maintainers = ["a"]\nlicense = "MIT"\n',
        "eager": '[bot]\nautomerge = true\nupdate = "weekly"\n',
        "quiet": '[bot]\nrerender = "request"\nupdate = "weekly"\n',
        "broken": "[bot\n",
        "odd": '[bot]\nupdate = "hourly"\n',
    }
    jobs, broken = forge.plan("rerender", records)
    assert jobs == [
        {"repo": "eager", "command": "rerender-automerge"},
        {"repo": "plain", "command": "rerender"},
    ]
    assert broken == ["broken", "odd"]
    jobs, _ = forge.plan("update", records)
    assert jobs == [
        {"repo": "eager", "command": "update"},
        {"repo": "quiet", "command": "update"},
    ]
    with pytest.raises(forge.ForgeError):
        forge.plan("delete", records)


def test_main_plan(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    monkeypatch.setattr(
        sys, "stdin", io.StringIO('{"a": "[bot]\\nupdate = \\"weekly\\""}')
    )
    assert forge.main(["plan", "update"]) == 0
    assert json.loads(capsys.readouterr().out) == [{"repo": "a", "command": "update"}]
