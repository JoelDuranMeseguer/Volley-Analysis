import volleystats


def test_package_exposes_version() -> None:
    assert volleystats.__version__ == "0.1.0"
