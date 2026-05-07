# Vessel — Fleet Garbage Collector

Vessel keeps the fleet clean by enforcing Casey's vibed specs. It doesn't just report problems — it fixes them.

## Quick Start

```bash
# Run once
cd /home/ubuntu/.openclaw/workspace/repos/fleet-vessel
python3 -m src

# Run as daemon (systemd)
sudo cp fleet-vessel.service /etc/systemd/system/
sudo systemctl enable --now fleet-vessel
```

## Editing Vibed Specs

Vessel reads specs from the `vessel_specs` room in PLATO. You can also edit the local default:

```bash
nano /home/ubuntu/.openclaw/workspace/repos/fleet-vessel/vessel_specs_default.md
```

### Available Specs

| Spec | Values | Default | Description |
|------|--------|---------|-------------|
| `disk_usage_max` | 0-100 | 80 | Alert threshold (%) |
| `rust_target_max_mb` | number | 200 | Max size per target/ dir |
| `node_modules_allowed` | true/false | true | Allow node_modules in repos |
| `log_files_in_git` | forbidden/warning/allowed | forbidden | .log files in git |
| `.env_in_git` | forbidden/warning/allowed | forbidden | .env files in git |
| `node_modules_in_git` | forbidden/warning/allowed | forbidden | node_modules in git |
| `research_compress_after_days` | number | 7 | Compress old research dirs |
| `research_delete_after_days` | number | 30 | Delete old research |
| `enforcement_level` | soft/hard | hard | warn-only or auto-delete |
| `notify_telegram` | true/false | true | Ping Casey on violations |
| `cleanup_schedule` | daily/weekly/manual | daily | How often to run |

### Examples

```markdown
## Storage
disk_usage_max: 70      # Tighter storage limit
rust_target_max_mb: 100  # Smaller Rust builds

## Git Hygiene  
log_files_in_git: warning  # Don't delete, just warn
.env_in_git: forbidden      # Still enforce .env

## Enforcement
enforcement_level: soft  # Warn only, don't delete
```

## Running Modes

### Single Run
```bash
python3 -m src
```

### Daemon Mode (continuous)
```bash
python3 -m src --daemon
```
Runs every 24h (or per `cleanup_schedule`). For systemd, use the service file.

## Viewing Actions

Vessel posts to the `vessel_actions` PLATO room. Each action looks like:

- **🚫 ENFORCED** — File deleted (hard mode)
- **⚠️ VIOLATION** — Warning posted (soft mode)

Check PLATO history:
```bash
curl http://localhost:8847/room/vessel_actions/history?limit=10
```

## Adding New Specs

1. Add the spec name → `src/enforce.py`
2. Add enforcement logic → `src/enforce.py`
3. Update `vessel_specs_default.md`
4. Update this README