"""The tool on freva-forge's sample data, as a Freva server would run it.

`pixi run -e test test` fetches the sample data and runs these.
"""

from pathlib import Path

import pytest
import xarray as xr
from freva_tool.local import check, try_tool

TOOL = Path(__file__).parents[1]
SAMPLES = TOOL / "sample-data"


def test_manifest() -> None:
    report = check(TOOL)
    assert report.ok, report.problems


@pytest.mark.parametrize(
    "sample", ["lonlat/tas_mon_2000.nc", "healpix/tas_mon_2000_nside8.nc"]
)
def test_run(sample: str, tmp_path: Path) -> None:
    outcome = try_tool(
        TOOL,
        {"variable": "tas", "operation": "max"},
        {"input_files": [str(SAMPLES / sample)]},
        tmp_path,
    )
    assert outcome.exit_code == 0 and outcome.problem is None
    [result] = outcome.results
    assert result["facets"] == {"project": "example"}
    with xr.open_dataset(result["path"]) as data:
        assert "time" not in data["tas"].dims
