import core
import core.redaction


def test_core_package_imports() -> None:
    assert core.__doc__ is not None
    assert core.redaction.__doc__ is not None
