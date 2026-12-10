import cli
from cli.main import main


def test_cli_package_imports() -> None:
    assert cli.__doc__ is not None
    assert callable(main)
    main()
