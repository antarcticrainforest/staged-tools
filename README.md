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
   | `forge.toml` | your GitHub handle(s) and a licence (MIT, BSD-3-Clause, Apache-2.0 or GPL-3.0-or-later) |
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
- `.github/workflows/rerender.yml` brings template changes to every tool
  (repositories with the topic `freva-tool`) as pull requests, weekly.
- The decisions are in `.github/scripts/forge.py`, tested in `tests/`.

## 📜 Licence

staged-tools' own scripts and workflows are [BSD-3-Clause](LICENSE). A
tool you add is under the licence in its `forge.toml` (the example's is
MIT, the default), and keeps it in its own repository.
