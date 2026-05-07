#!/usr/bin/env python3
"""
Vessel — Fleet's Git-Native Garbage Collector
Main entry point.

Usage:
    python3 -m vessel          # Run once
    python3 -m vessel --daemon # Run continuously (for systemd)
"""
import sys
import argparse
import time
from pathlib import Path
from .vessel import (
    VESSEL_ID, VESSEL_VERSION, DEFAULT_SPECS, LOCAL_SPECS_FILE,
    VESSEL_SPECS_ROOM, PLATO_BASE_URL
)
from .plato import register_vessel, read_vibed_specs
from .enforce import run_enforcement


def load_specs() -> dict:
    """Load vibed specs from PLATO or local fallback."""
    print(f"[*] Reading specs from PLATO ({VESSEL_SPECS_ROOM})...")
    specs = read_vibed_specs()
    
    if specs is None:
        print(f"[*] PLATO unreachable, loading local specs...")
        if LOCAL_SPECS_FILE.exists():
            text = LOCAL_SPECS_FILE.read_text()
            from .plato import parse_spec_text
            specs = parse_spec_text(text)
        else:
            print(f"[!] No local specs found, using defaults")
            specs = DEFAULT_SPECS
    
    print(f"[*] Specs loaded: enforcement={specs.get('enforcement_level', 'soft')}")
    return specs


def daemon_loop():
    """Run as a daemon (for systemd service)."""
    print(f"[*] Vessel v{VESSEL_VERSION} starting in daemon mode...")
    
    # Register in turbo_identity
    register_vessel(VESSEL_ID, VESSEL_VERSION)
    
    schedule = "daily"  # Will be updated from specs
    last_run = time.time()
    
    while True:
        specs = load_specs()
        schedule = specs.get("cleanup_schedule", "daily")
        
        # Run enforcement
        run_enforcement(specs)
        
        # Sleep based on schedule
        if schedule == "hourly":
            interval = 3600
        elif schedule == "daily":
            interval = 86400
        elif schedule == "weekly":
            interval = 604800
        else:
            interval = 3600  # Default to hourly
        
        print(f"[*] Next run in {interval}s ({schedule})")
        time.sleep(interval)


def main():
    parser = argparse.ArgumentParser(description="Vessel — Fleet's Garbage Collector")
    parser.add_argument("--daemon", action="store_true", help="Run continuously")
    args = parser.parse_args()
    
    print(f"=== Vessel v{VESSEL_VERSION} ===")
    
    # Register identity
    register_vessel(VESSEL_ID, VESSEL_VERSION)
    
    if args.daemon:
        daemon_loop()
    else:
        # Run once
        specs = load_specs()
        run_enforcement(specs)


if __name__ == "__main__":
    main()