# Vessel Vibed Specs — Casey's Limits
# Edit this file to change Vessel's behavior, or post to vessel_specs in PLATO

## Storage
disk_usage_max: 80      # Alert at 80%, auto-clean at 85%
rust_target_max_mb: 200  # Per-repo, per target/ dir

## Git Hygiene  
log_files_in_git: forbidden  # No .log files committed to git
.env_in_git: forbidden       # No .env files committed to git
node_modules_in_git: forbidden  # No node_modules in git

## Research
research_compress_after_days: 7   # Compress sessions older than N days
research_delete_after_days: 30     # Delete compressed research older than N days

## Enforcement
enforcement_level: hard  # soft=warn only, hard=auto-delete
notify_telegram: true    # Also ping Casey on Telegram for hard violations

## Schedule
cleanup_schedule: daily  # daily | weekly | manual