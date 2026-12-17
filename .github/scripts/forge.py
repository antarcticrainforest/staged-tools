"""What staged-tools' workflows decide: stdlib only, tested in tests/.

    python .github/scripts/forge.py changed BASE HEAD     # tools a PR touches (JSON)
    python .github/scripts/forge.py validate tools/NAME   # a contribution's rules
    python .github/scripts/forge.py ready                 # tools to create (JSON)
    python .github/scripts/forge.py answers tools/NAME    # copier -d arguments
    python .github/scripts/forge.py info tools/NAME KEY   # name, summary, maintainers
    python .github/scripts/forge.py command < TEXT        # a comment's bot command
    python .github/scripts/forge.py lock-changes < JSON   # pixi update --json, a table
    python .github/scripts/forge.py template-only < PATHS # paths automerge refuses
    python .github/scripts/forge.py checks < JSON         # check runs: passed/failed/…
    python .github/scripts/forge.py ruleset APP_ID        # a tool repo's main ruleset
    python .github/scripts/forge.py plan KIND < JSON      # what migrate.yml does where

The manifest itself is checked by ``freva-tool check``; this checks what
freva-forge adds: the folder, ``.freva-forge.toml``, what may be in a tool.
"""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

TOOLS = Path("tools")
EXAMPLE = "example"
"""Kept in staged-tools as the one to copy; never created."""
NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
HANDLE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
LICENSES: Dict[str, str] = {
    "MIT": "mit",
    "BSD-3-Clause": "bsd-3-clause",
    "Apache-2.0": "apache-2.0",
    "GPL-3.0-or-later": "gpl-3.0",
}
"""SPDX names in .freva-forge.toml, and the template's keys for them."""
FROM_TEMPLATE = (".github", "LICENSE", ".copier-answers.yml", ".pre-commit-config.yaml")
"""What a contribution can't bring: the template makes it."""
REQUIRED = ("freva-tool.toml", ".freva-forge.toml", "pixi.toml", "tests")
MAX_FILE_BYTES = 1024 * 1024
RESERVED = frozenset(
    {".github", "staged-tools", "tool-template", "sample-data", EXAMPLE}
)
"""Names of freva-forge's own repositories."""


COMMANDS = {
    "rerender and automerge": "rerender-automerge",
    "rerender": "rerender",
    "update": "update",
    "check": "check",
    "automerge": "automerge",
}
"""What maintainers write after "please", and the bot's name for it
(longest first: the regular expressions try them in this order)."""
_PHRASES = "|".join(p.replace(" ", r"\s+") for p in COMMANDS)
ASK = re.compile(
    r"@freva-forge-admin,?\s+please\s+(" + _PHRASES + r")\b", re.IGNORECASE
)


FORM = re.compile(
    r"^###\s*Command\s*\n+\s*(" + _PHRASES + r")\s*$",
    re.IGNORECASE | re.MULTILINE,
)
"""The answer in the issue form "Use a bot command"."""


MERGEABLE = (
    ".github/",
    "LICENSE",
    ".copier-answers.yml",
    ".pre-commit-config.yaml",
    ".gitignore",
    "pixi.lock",
)
"""What a bot pull request may change and still be merged on request:
the files the template owns, and the lock file. Not .freva-forge.toml (it names
the maintainers), not the tool's code or manifest."""
CHECK_OK = frozenset({"success", "neutral", "skipped"})
BOT_DEFAULTS: Dict[str, Any] = {
    "rerender": "auto",
    "automerge": False,
    "update": "request",
}
"""A tool's ``[bot]`` table when it says nothing: template changes come as
pull requests by themselves, but nobody merges them but the maintainers,
and the environment changes only when asked."""
BOT_CHOICES: Dict[str, tuple[str, ...]] = {
    "rerender": ("auto", "request"),
    "update": ("request", "weekly"),
}
KINDS = ("rerender", "update")
"""What migrate.yml does: rerender after a template change, the weekly update."""


class ForgeError(ValueError):
    """A contribution breaks a rule."""


def changed_tools(paths: Sequence[str]) -> List[str]:
    """The tools (folder names) among changed paths, sorted."""
    names = set()
    for path in paths:
        parts = Path(path).parts
        if len(parts) >= 3 and parts[0] == str(TOOLS):
            names.add(parts[1])
    return sorted(names)


def load_toml(path: Path) -> Dict[str, Any]:
    """A TOML file, or why it can't be read."""
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ForgeError(f"{path} is missing") from None
    except tomllib.TOMLDecodeError as error:
        raise ForgeError(f"{path}: {error}") from None


def forge_record(tool: Path) -> Dict[str, Any]:
    """``.freva-forge.toml``, checked: maintainers and a licence."""
    record = load_toml(tool / ".freva-forge.toml")
    maintainers = record.get("maintainers")
    if not isinstance(maintainers, list) or not maintainers:
        raise ForgeError('.freva-forge.toml: maintainers = ["your-github-handle", ...]')
    bad = [m for m in maintainers if not isinstance(m, str) or not HANDLE.match(m)]
    if bad:
        raise ForgeError(f".freva-forge.toml: not GitHub handles: {bad}")
    if record.get("license") not in LICENSES:
        raise ForgeError(
            f".freva-forge.toml: license must be one of {', '.join(LICENSES)}"
        )
    bot_settings(record)
    return record


def bot_settings(record: Dict[str, Any]) -> Dict[str, Any]:
    """The ``[bot]`` table of a ``.freva-forge.toml``, checked, with the defaults."""
    table = record.get("bot", {})
    if not isinstance(table, dict):
        raise ForgeError(".freva-forge.toml: [bot] must be a table")
    unknown = sorted(set(table) - set(BOT_DEFAULTS))
    if unknown:
        raise ForgeError(
            f".freva-forge.toml: unknown [bot] settings: {', '.join(unknown)}"
        )
    settings = {**BOT_DEFAULTS, **table}
    for key, choices in BOT_CHOICES.items():
        if settings[key] not in choices:
            raise ForgeError(
                f'.freva-forge.toml: [bot] {key} = "{'" or "'.join(choices)}"'
            )
    if not isinstance(settings["automerge"], bool):
        raise ForgeError(".freva-forge.toml: [bot] automerge = true or false")
    return settings


def plan(kind: str, records: Dict[str, str]) -> tuple[List[Dict[str, str]], List[str]]:
    """What to do in which tool for ``kind`` (see ``KINDS``), from each
    tool's ``.freva-forge.toml`` text; and the tools whose .freva-forge.toml is broken
    (left alone)."""
    if kind not in KINDS:
        raise ForgeError(f"kind: one of {', '.join(KINDS)}")
    jobs: List[Dict[str, str]] = []
    broken: List[str] = []
    for name, text in sorted(records.items()):
        try:
            settings = bot_settings(tomllib.loads(text))
        except (tomllib.TOMLDecodeError, ForgeError):
            broken.append(name)
            continue
        if kind == "rerender" and settings["rerender"] == "auto":
            command = "rerender-automerge" if settings["automerge"] else "rerender"
            jobs.append({"repo": name, "command": command})
        elif kind == "update" and settings["update"] == "weekly":
            jobs.append({"repo": name, "command": "update"})
    return jobs, broken


def validate(tool: Path) -> List[str]:
    """Every rule ``tool`` (a folder under tools/) breaks."""
    problems: List[str] = []
    name = tool.name
    if not NAME.match(name):
        problems.append(
            f"{name}: a tool's folder is lower case letters, digits, - and _"
        )
    if name in RESERVED - {EXAMPLE}:
        problems.append(f"{name} is the name of a freva-forge repository")
    for required in REQUIRED:
        if not (tool / required).exists():
            problems.append(f"{required} is missing")
    for made in FROM_TEMPLATE:
        if (tool / made).exists():
            problems.append(f"{made}: comes from the template, please remove it")
    try:
        forge_record(tool)
    except ForgeError as error:
        problems.append(str(error))
    if (tool / "freva-tool.toml").is_file():
        try:
            manifest = load_toml(tool / "freva-tool.toml")
            if manifest.get("name") != name:
                found = manifest.get("name")
                problems.append(
                    f"freva-tool.toml: name = {found!r}, but the folder is {name!r}"
                )
        except ForgeError as error:
            problems.append(str(error))
    tests = tool / "tests"
    if tests.is_dir() and not list(tests.glob("test_*.py")):
        problems.append("tests/ has no test_*.py")
    for path in sorted(tool.rglob("*")):
        if path.is_file() and path.stat().st_size > MAX_FILE_BYTES:
            problems.append(
                f"{path.relative_to(tool)} is over 1 MB: data for tests belongs in "
                "freva-forge/sample-data"
            )
    return problems


def ready(tools: Path = TOOLS) -> List[str]:
    """The tools to create: every folder but the example."""
    if not tools.is_dir():
        return []
    return sorted(p.name for p in tools.iterdir() if p.is_dir() and p.name != EXAMPLE)


def author(manifest: Dict[str, Any], fallback: str) -> Dict[str, str]:
    """The first author as name and e-mail (a GitHub no-reply without one)."""
    authors = manifest.get("authors") or [fallback]
    match = re.match(r"^\s*(.*?)\s*<([^>]+)>\s*$", str(authors[0]))
    if match:
        return {"name": match.group(1), "email": match.group(2)}
    return {"name": str(authors[0]), "email": f"{fallback}@users.noreply.github.com"}


def answers(tool: Path) -> List[str]:
    """``copier copy`` arguments that make the template's files for ``tool``."""
    record = forge_record(tool)
    manifest = load_toml(tool / "freva-tool.toml")
    who = author(manifest, record["maintainers"][0])
    data = {
        "tool_name": tool.name,
        "title": str(manifest.get("title") or tool.name),
        "summary": str(manifest.get("summary", "")),
        "author_name": who["name"],
        "author_email": who["email"],
        "maintainers": ", ".join(record["maintainers"]),
        "license": LICENSES[record["license"]],
    }
    args: List[str] = []
    for key, value in data.items():
        args += ["--data", f"{key}={value}"]
    return args


def info(tool: Path, key: str) -> str:
    """One fact for a workflow: name, summary or maintainers (one per line)."""
    if key == "name":
        return tool.name
    if key == "summary":
        return str(load_toml(tool / "freva-tool.toml").get("summary", ""))
    if key == "maintainers":
        return "\n".join(forge_record(tool)["maintainers"])
    raise ForgeError(f"unknown key {key}")


def command(text: str) -> Optional[str]:
    """The first bot command in an issue or comment
    (``@freva-forge-admin, please rerender``), else the one picked in the
    issue form (which mentions the bot in its title), if any."""
    found = ASK.search(text)
    if not found and "@freva-forge-admin" in text.lower():
        found = FORM.search(text)
    if not found:
        return None
    return COMMANDS[" ".join(found.group(1).lower().split())]


def _version(entry: Optional[Dict[str, Any]]) -> Optional[str]:
    """A locked package's version: given, or from its file name
    (``name-version-build.conda``, ``name-version-tags.whl``)."""
    if not entry:
        return None
    if entry.get("version"):
        return str(entry["version"])
    url = str(entry.get("conda") or entry.get("pypi") or "")
    stem = url.rsplit("/", 1)[-1]
    for suffix in (".conda", ".tar.bz2", ".whl", ".tar.gz", ".zip"):
        stem = stem.removesuffix(suffix)
    if url.endswith((".conda", ".tar.bz2")):
        parts = stem.rsplit("-", 2)
        return parts[1] if len(parts) == 3 else None
    parts = stem.split("-")
    return parts[1] if len(parts) > 1 else None


def lock_changes(report: Dict[str, Any]) -> str:
    """``pixi update --json`` as a Markdown table: one row per environment
    and package, the platforms merged when they agree."""
    rows: Dict[tuple[str, str, str, str], List[str]] = {}
    for environment, platforms in sorted(report.get("environment", {}).items()):
        for platform, changes in sorted(platforms.items()):
            for change in changes:
                before = _version(change.get("before")) or "\u2014"
                after = _version(change.get("after")) or "\u2014"
                key = (environment, str(change.get("name")), before, after)
                rows.setdefault(key, []).append(platform)
    if not rows:
        return "No package changed."
    lines = [
        "| environment | package | before | after | platforms |",
        "|---|---|---|---|---|",
    ]
    for (environment, name, before, after), where in sorted(rows.items()):
        lines.append(
            f"| {environment} | {name} | {before} | {after} | {', '.join(where)} |"
        )
    return "\n".join(lines)


def not_mergeable(paths: Sequence[str]) -> List[str]:
    """The paths automerge refuses (see ``MERGEABLE``)."""
    return [
        path
        for path in paths
        if not any(
            path.startswith(allowed) if allowed.endswith("/") else path == allowed
            for allowed in MERGEABLE
        )
    ]


def checks_state(runs: Sequence[Dict[str, Any]]) -> str:
    """``pending``, ``passed`` or ``failed`` for a commit's check runs
    (``check_runs`` of the GitHub API); no runs yet is pending."""
    if not runs or any(run.get("status") != "completed" for run in runs):
        return "pending"
    if all(run.get("conclusion") in CHECK_OK for run in runs):
        return "passed"
    return "failed"


def ruleset(app_id: int) -> Dict[str, Any]:
    """A tool repository's ruleset for main: changes by pull request with
    an approval and a green CI, no force pushes, no deletion. The bot may
    merge pull requests without the approval (``please automerge``, which
    checks the CI itself); nobody pushes to main directly."""
    return {
        "name": "main",
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "bypass_actors": [
            {
                "actor_id": app_id,
                "actor_type": "Integration",
                "bypass_mode": "pull_request",
            }
        ],
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {
                "type": "pull_request",
                "parameters": {
                    "required_approving_review_count": 1,
                    "dismiss_stale_reviews_on_push": True,
                    "require_code_owner_review": False,
                    "require_last_push_approval": False,
                    "required_review_thread_resolution": False,
                },
            },
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": False,
                    "required_status_checks": [{"context": "Check and test"}],
                },
            },
        ],
    }


def git_changed(base: str, head: str) -> List[str]:
    """Paths changed between two commits."""
    out = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...{head}"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def main(argv: Optional[List[str]] = None) -> int:
    """Run a command; problems go to stderr (as GitHub annotations)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(__doc__, file=sys.stderr)
        return 2
    action, rest = args[0], args[1:]
    try:
        if action == "changed":
            print(json.dumps(changed_tools(git_changed(rest[0], rest[1]))))
        elif action == "validate":
            problems = validate(Path(rest[0]))
            for problem in problems:
                print(f"::error file={rest[0]}::{problem}", file=sys.stderr)
            if problems:
                return 1
            print(f"{Path(rest[0]).name}: ok")
        elif action == "ready":
            print(json.dumps(ready()))
        elif action == "answers":
            print("\n".join(answers(Path(rest[0]))))
        elif action == "info":
            print(info(Path(rest[0]), rest[1]))
        elif action == "command":
            print(command(sys.stdin.read()) or "")
        elif action == "template-only":
            refused = not_mergeable(sys.stdin.read().split())
            print("\n".join(refused))
            return 1 if refused else 0
        elif action == "checks":
            print(checks_state(json.loads(sys.stdin.read()).get("check_runs", [])))
        elif action == "plan":
            jobs, broken = plan(rest[0], json.loads(sys.stdin.read() or "{}"))
            for name in broken:
                print(
                    f"::warning::{name}: .freva-forge.toml is broken, left alone",
                    file=sys.stderr,
                )
            print(json.dumps(jobs))
        elif action == "ruleset":
            print(json.dumps(ruleset(int(rest[0]))))
        elif action == "lock-changes":
            text = sys.stdin.read().strip()
            print(lock_changes(json.loads(text) if text else {}))
        else:
            print(f"unknown command {action}", file=sys.stderr)
            return 2
    except (ForgeError, IndexError, ValueError) as error:
        print(f"::error::{error or 'missing arguments'}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
