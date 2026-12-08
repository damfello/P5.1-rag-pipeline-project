"""Smoke test: the package is installed from src/ and importable."""

from pathlib import Path

import northstar_rag


def test_package_is_imported_from_src_layout() -> None:
    package_dir = Path(northstar_rag.__file__).resolve().parent
    assert package_dir.parent.name == "src"
    assert package_dir.name == "northstar_rag"
