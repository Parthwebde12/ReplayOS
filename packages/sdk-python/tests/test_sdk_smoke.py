import sdk_python


def test_sdk_package_imports() -> None:
    assert sdk_python.__doc__ is not None
