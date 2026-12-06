import os
import sys
import pytest
from pathlib import Path
from starlette.testclient import TestClient
from unittest.mock import MagicMock
import subprocess

BASE_DIR = Path(__file__).resolve().parent.parent / "skytracker_onboard"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import api

client = TestClient(api.app)


def test_carrier_code_updater_paths_and_endpoints(monkeypatch):
    """Verify BUG-005 fix: UPDATE_SCRIPT is resolved absolutely and endpoints trigger without error."""
    mock_run = MagicMock(return_value=subprocess.CompletedProcess(args=[], returncode=0, stdout="Success", stderr=""))
    monkeypatch.setattr("subprocess.run", mock_run)

    assert os.path.isabs(api.UPDATE_SCRIPT)
    assert os.path.exists(api.UPDATE_SCRIPT)
    assert os.path.basename(api.UPDATE_SCRIPT) == "update_codes.py"

    # Canonical endpoint
    r1 = client.post("/api/update-codes")
    assert r1.status_code == 200
    assert "started in background" in r1.json()["message"]

    # Legacy endpoint
    r2 = client.post("/update-codes")
    assert r2.status_code == 200
    assert "started in background" in r2.json()["message"]

    assert mock_run.call_count >= 2
