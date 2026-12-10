import collector


def test_collector_package_imports() -> None:
    assert collector.__doc__ is not None
