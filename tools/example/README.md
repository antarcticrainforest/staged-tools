# Example: statistics along time

Computes the mean, minimum or maximum of a variable along time.

A [Freva](https://github.com/freva-org/freva-nextgen) tool from
[freva-forge](https://github.com/freva-forge). 🔨

## Running it

On a Freva server that has it installed:

```console
freva-client tool show example
freva-client tool run example variable=tas --follow
```

## Developing it

You need [pixi](https://pixi.sh):

```console
pixi run sample-data                     # freva-forge's sample data
pixi run -e test check                   # is the manifest valid?
pixi run -e test test                    # the tests
pixi run -e test freva-tool try variable=tas \
    --files input_files='sample-data/lonlat/tas_mon_2000.nc'
```

`freva-tool.toml` is the manifest: its parameters, how it runs.
`pixi.toml` is the environment: add what the tool needs and commit
`pixi.lock`. The code is in `src/`, the tests in `tests/`.

## Want more?

[showcase](https://github.com/freva-forge/showcase) is a tool to learn
from: one parameter of every type, results with captions, warnings on
stderr, and modes that make it fail, sleep, run out of memory or flood
the log, all commented.

## Releasing

Bump `version` in `freva-tool.toml`, then tag it: `git tag v0.2.0 && git push --tags`.
Freva servers install a release with
`freva-client tool install freva-forge/example@v0.2.0 --into ...`.

Maintainers: @your-github-handle
