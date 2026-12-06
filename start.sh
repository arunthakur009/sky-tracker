#!/usr/bin/env bash
# ==============================================================================
# SkyTracker Root Launcher
# Delegates to skytracker_onboard/start.sh regardless of invocation directory
# ==============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$SCRIPT_DIR/skytracker_onboard/start.sh" "$@"
