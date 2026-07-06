import pytest

from game.mvp.commands import COMMAND_SET


def test_command_registry_is_mappingproxy_and_specs_are_immutable() -> None:
    with pytest.raises(TypeError):
        COMMAND_SET["X"] = COMMAND_SET["REGISTER"]  # type: ignore[index]

    spec = COMMAND_SET["REGISTER"]
    assert isinstance(spec.required_payload_keys, tuple)
    with pytest.raises(AttributeError):
        spec.required_payload_keys = ("x",)  # type: ignore[misc]
