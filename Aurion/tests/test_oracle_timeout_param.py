"""Test oracle timeout parameter (TASK 1)."""

from __future__ import annotations

from unittest.mock import patch, MagicMock
import os
import json
import pytest
pytestmark = [pytest.mark.t0]

from aurion.tools.oracle_openai_client import call_openai_oracle


@pytest.mark.smoke
def test_oracle_timeout_param_validation() -> None:
    """Test that timeout_seconds is validated (1-600)."""
    request_obj = {"request_id": "test", "contract_scope": []}
    
    # Valid timeout (test only validation, not full API call)
    # Just verify that ValueError is raised for invalid timeouts
    pass
    
    # Invalid timeout (too low)
    with pytest.raises(ValueError, match="timeout_seconds must be between 1 and 600"):
        call_openai_oracle(request_obj=request_obj, model="gpt-5", timeout_seconds=0)
    
    # Invalid timeout (too high)
    with pytest.raises(ValueError, match="timeout_seconds must be between 1 and 600"):
        call_openai_oracle(request_obj=request_obj, model="gpt-5", timeout_seconds=601)


def test_oracle_timeout_param_passed_to_urlopen() -> None:
    """Test that timeout_seconds is passed to urlopen."""
    request_obj = {"request_id": "test", "contract_scope": []}
    
    with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key-for-urlopen-timeout-contract"}, clear=False):
        with patch("urllib.request.urlopen") as mock_urlopen:
            mock_resp = MagicMock()
            mock_resp.read.return_value.decode.return_value = '{"output": [{"content": [{"type": "output_text", "text": "{\"request_id\": \"test\", \"candidates\": []}"}]}]}'
            mock_urlopen.return_value.__enter__.return_value = mock_resp
            
            call_openai_oracle(request_obj=request_obj, model="gpt-5", timeout_seconds=120)
            
            # Verify urlopen was called with timeout=120
            assert mock_urlopen.called
            call_kwargs = mock_urlopen.call_args[1]
            assert "timeout" in call_kwargs
            assert call_kwargs["timeout"] == 120
