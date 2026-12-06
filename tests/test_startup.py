import os
import stat
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_startup_scripts_exist_and_executable():
    """Verify BUG-022 fix: Startup scripts exist, have executable permissions, and resolve project paths."""
    root_start = REPO_ROOT / "start.sh"
    onboard_start = REPO_ROOT / "skytracker_onboard" / "start.sh"

    assert root_start.exists(), "Root start.sh must exist"
    assert onboard_start.exists(), "skytracker_onboard/start.sh must exist"

    # Check executable bit
    root_stat = os.stat(root_start)
    assert bool(root_stat.st_mode & stat.S_IXUSR), "Root start.sh must be executable"

    onboard_stat = os.stat(onboard_start)
    assert bool(onboard_stat.st_mode & stat.S_IXUSR), "skytracker_onboard/start.sh must be executable"

    # Verify directory-independence pattern
    content = onboard_start.read_text()
    assert 'SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"' in content
    assert 'fuser -k 8000/tcp' in content
    assert 'cleanup' in content
