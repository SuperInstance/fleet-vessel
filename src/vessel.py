"""
Vessel — Fleet's Git-Native Garbage Collector Agent
Enforces Casey's vibed specs, keeps the fleet clean.
"""
from pathlib import Path

# Identity
VESSEL_ID = "vessel"
VESSEL_VERSION = "0.1.0"

# PLATO Rooms
VESSEL_SPECS_ROOM = "vessel_specs"      # Where Casey writes vibed specs
VESSEL_ACTIONS_ROOM = "vessel_actions" # Where Vessel posts enforcement actions
TURBO_IDENTITY_ROOM = "turbo_identity"  # Registration room

# Paths
ROOT_DIR = Path("/home/ubuntu/.openclaw/workspace")
REPOS_DIR = ROOT_DIR / "repos"
PLATO_BASE_URL = "http://localhost:8847"
LOCAL_SPECS_FILE = ROOT_DIR / "fleet-vessel" / "vessel_specs_default.md"
VESSEL_IDENTITY_FILE = ROOT_DIR / ".vessel_identity"

# Default vibed specs (fallback if PLATO is unreachable)
DEFAULT_SPECS = {
    "disk_usage_max": 80,           # percent
    "rust_target_max_mb": 200,      # MB per target/ dir
    "node_modules_allowed": True,
    "log_files_in_git": "forbidden",  # forbidden | warning | allowed
    ".env_in_git": "forbidden",
    "node_modules_in_git": "forbidden",
    "research_compress_after_days": 7,
    "research_delete_after_days": 30,
    "enforcement_level": "hard",     # soft | hard
    "notify_telegram": True,
    "cleanup_schedule": "daily",
}