from pathlib import Path

import pytest

ML_ROOT = Path(__file__).parents[1]
AREAS = ("training", "evaluation", "interpretability", "datasets")


@pytest.mark.parametrize("area", AREAS)
def test_area_is_documented(area: str) -> None:
    assert (ML_ROOT / area / "README.md").is_file()


@pytest.mark.parametrize("area", AREAS)
def test_area_does_not_shadow_installed_packages(area: str) -> None:
    assert not (ML_ROOT / area / "__init__.py").exists()
