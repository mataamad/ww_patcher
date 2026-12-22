"""pytest wrapper for the golden-SHA regression harness.

Each build config is rebuilt from its pristine base and its SHA-256 compared to the recorded
golden in golden.json. A red test means the output bytes changed — a bug in a refactor that was
meant to be byte-identical, OR an intentional change (then re-run `python tests/golden.py --bless`
after runtime-confirming the new build).
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import golden as g  # noqa: E402

_GOLDEN = g.load_golden()


@pytest.mark.parametrize("name", list(g.CONFIGS))
def test_build_byte_identical(name):
    expected = _GOLDEN.get(name)
    assert expected, f"no golden SHA for '{name}' — run: python tests/golden.py --bless"
    assert g.build_sha(name) == expected, (
        f"'{name}' output changed vs golden.json. If intentional, runtime-confirm then "
        f"`python tests/golden.py --bless`."
    )
