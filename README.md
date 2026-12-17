# 📬 staged-tools

The way into [freva-forge](https://github.com/freva-forge): add your tool
here with a pull request, and once it's merged, it gets a repository of
its own, `freva-forge/<your-tool>`. 🎉

> [!NOTE]
> 🚧 freva-forge is a prototype and still being planned. Things may
> change, and feedback is very welcome: [open an issue](https://github.com/freva-forge/staged-tools/issues).

## ✨ Adding your tool

1. 🍴 **Fork** this repository.
2. 📁 **Copy** `tools/example/` to `tools/<your-tool>/`. The folder's name
   is your tool's name: lower case letters, digits, `-` and `_`.
3. ✏️ **Fill it in:**

   | File | What |
   |---|---|
   | `freva-tool.toml` | the manifest: `name` (the folder's name), a summary, the parameters, how it runs |
   | `pixi.toml` | what your tool needs (conda-forge packages) |
   | `.freva-forge.toml` (a hidden file: `ls -a`) | your GitHub handle(s) and a licence (MIT, BSD-3-Clause, Apache-2.0 or GPL-3.0-or-later) |
   | `src/` | your code; it reads the job input and writes results |
   | `tests/` | at least one run on the [sample data](https://github.com/freva-forge/sample-data) |
   | `README.md` | what the tool does, for its users |

4. 📬 **Open a pull request.** CI checks the manifest, builds the
   environment and runs your tests; a reviewer goes through it with you. 🧐

That's it! When it's merged, a bot creates `freva-forge/<your-tool>` from
[the template](https://github.com/freva-forge/tool-template) and your
files, makes you its maintainer, and takes the folder out of here.

The [guide to writing a tool](https://freva-nextgen.readthedocs.io/en/latest/tools/writing/)
explains the manifest, the job input and results; [CONTRIBUTING](https://github.com/freva-forge/.github/blob/main/CONTRIBUTING.md)
says what reviewers look for.

## 🧪 Trying it before the pull request

With [pixi](https://pixi.sh) installed:

```console
cd tools/<your-tool>
pixi run sample-data            # fetches freva-forge's sample data
pixi run -e test check          # is the manifest valid?
pixi run -e test test           # your tests
pixi run -e test freva-tool try variable=tas \
    --files input_files='sample-data/healpix/tas_mon_2000_nside8.nc'
```

You don't need to commit `pixi.lock`: the bot makes it when it creates
your repository.

## 🔧 For freva-forge's admins

- `.github/workflows/check.yml` checks the tools a pull request touches,
  with a read-only token and no secrets (it runs contributors' code).
- `.github/workflows/create.yml` runs on merges to `main`: it needs the
  org's GitHub App, its id in the variable `FORGE_APP_ID` and its key in
  the secret `FORGE_APP_PRIVATE_KEY`, for this repository only.
- `.github/workflows/command.yml` does what maintainers ask for in their
  tool's repository (see below); `migrate.yml` what the tools allow the bot
  to do by itself (after template changes, weekly updates). Both leave the
  work to `tool-job.yml`. Tool repositories start it with a second
  app, freva-forge-dispatch (only *Actions: write*, only on this
  repository; its id and key are the org-wide `FORGE_DISPATCH_APP_ID` and
  `FORGE_DISPATCH_PRIVATE_KEY`). That key is readable in every tool
  repository, so `command.yml` checks each request again, and the tool's
  code runs in a job without any token.
- Renovate keeps the actions here up to date (`renovate.json`), pinned to
  commits: this repository holds the bot's key.
- The decisions are in `.github/scripts/forge.py`, tested in `tests/`.

## 🤖 Asking the bot

In a tool's repository, its maintainers and freva-forge's reviewers can
open an issue with the form "🤖 Use a bot command", or write in any issue
or comment:

| | |
|---|---|
| `@freva-forge-admin, please rerender` | bring the files that follow the template (CI, pre-commit, licence) up to date |
| `@freva-forge-admin, please update` | rerender, and update `pixi.lock`; the changes are listed in the pull request |
| `@freva-forge-admin, please check` | check the manifest and run the tests; the result comes as a comment |
| `@freva-forge-admin, please automerge` | in a pull request the bot opened: merge it as soon as its CI is green |
| `@freva-forge-admin, please rerender and automerge` | both at once: rerender, and merge that pull request once its CI is green |

In an issue, the bot opens a pull request that closes it. In a pull
request (from a branch of the tool's repository, not a fork), it pushes to
that pull request. Nothing runs on a schedule: tools change when their
maintainers ask.

`automerge` stands in for the review: the bot merges only its own pull
requests, only if nobody else pushed to them, only if they change nothing
but the template's files and `pixi.lock` (not `.freva-forge.toml`, not the code),
and only once the CI passed on that very commit. There is no "update and
automerge": a new environment is for people to look at before it lands. Tool repositories'
rulesets let the bot merge pull requests without an approval for this
(`forge.py ruleset`); nobody, the bot included, pushes to `main`.

## 🗓️ What the bot does by itself

Each tool says in its `.freva-forge.toml` what the bot may do without being asked:

```toml
[bot]
rerender = "auto"     # "auto": a pull request when the template changes; "request": only when asked
automerge = false     # true: the bot merges its rerender pull requests once their CI is green
update = "request"    # "weekly": a pull request with pixi update every Monday (never merged by the bot)
```

These are the defaults for a tool without a `[bot]` table. A merge to
tool-template starts `.github/workflows/migrate.yml` here, which opens or
updates one `forge/rerender` pull request per tool with `rerender = "auto"`.
On Mondays it opens or updates one `forge/update` pull request per tool
with `update = "weekly"`. Updates are never merged by the bot: a new
environment is for people to look at. Turning on `automerge` is the
maintainers' choice; the template's changes were reviewed in tool-template.

## 📜 Licence

staged-tools' own scripts and workflows are [BSD-3-Clause](LICENSE). A
tool you add is under the licence in its `.freva-forge.toml` (the example's is
MIT, the default), and keeps it in its own repository.
