import pytest

pytestmark = [pytest.mark.studio]

def test_intake_cli_importable():
    # Ensures CLI module has no syntax errors and can be imported.
    import studio.intake_cli  # noqa: F401
