"""End-to-end gate wrapper: the whole agent-service vertical slice must pass
on a fresh workdir through the production HTTP path (AGENT_SERVICE_MVP)."""

from __future__ import annotations

import pytest

pytestmark = [pytest.mark.api, pytest.mark.studio]


def test_studio_agent_service_mvp_gate_passes():
    from tools.studio_agent_service_mvp_gate_v1 import main

    assert main() == 0
