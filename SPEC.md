# Vessel — Fleet Garbage Collector

**Vessel** is the fleet's git-native garbage collector. It enforces Casey's vibed specs, not just reports them.

## Architecture

```
Casey edits vibed specs 
        ↓
   vessel_specs (PLATO room)
        ↓
    Vessel reads specs
        ↓
   Enforces against fleet
        ↓
   Posts to vessel_actions (PLATO room)
        ↓
   🚫 ENFORCED (hard) or ⚠️ VIOLATION (soft)
```

## Components

### `src/vessel.py` — Identity
- `VESSEL_ID = "vessel"`
- PLATO room names: `vessel_specs`, `vessel_actions`, `turbo_identity`

### `src/plato.py` — PLATO Integration
- `register_vessel()` — registers in turbo_identity on startup
- `read_vibed_specs()` — reads latest message from vessel_specs room
- `parse_spec_text()` — parses markdown specs into dict
- `post_violation()` / `post_enforcement()` — posts actions to vessel_actions

### `src/enforce.py` — Enforcement Engine
Enforces each spec type:

| Spec | Behavior |
|------|----------|
| `disk_usage_max` | Cleans Rust targets + node_modules if disk > threshold+5% |
| `rust_target_max_mb` | Deletes `target/` dirs over size limit |
| `node_modules_allowed` | Deletes `node_modules/` if not allowed |
| `log_files_in_git` | Warns or removes `.log` files from git index |
| `.env_in_git` | Warns or removes `.env` files from git index |
| `node_modules_in_git` | Warns or removes `node_modules` from git index |
| `research_compress_after_days` | Creates SUMMARY.md for old research dirs |
| `research_delete_after_days` | Deletes old compressed research |

### `src/main.py` — Entry Point
- `--daemon` flag for continuous operation
- Reads specs from PLATO → falls back to local `vessel_specs_default.md`
- Registers in turbo_identity on startup

## Vibed Specs

Vessel reads specs from the `vessel_specs` PLATO room. Casey's specs look like:

```
disk_usage_max: 80%           # Alert at 80%, auto-clean at 85%
rust_target_max_mb: 500        # Per-repo target/ dir limit
node_modules_allowed: true     # Whether node_modules is ok
log_files_in_git: forbidden    # forbidden | warning | allowed
research_compress_after_days: 7
enforcement_level: soft       # soft (warn) | hard (delete)
cleanup_schedule: daily        # daily | weekly | manual
```

### Enforcement Levels

- **soft**: Posts ⚠️ VIOLATION tile to PLATO, no deletion
- **hard**: Deletes violating files/dirs, posts 🚫 ENFORCED tile

## Systemd Service

Install:
```bash
sudo cp fleet-vessel.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable fleet-vessel
sudo systemctl start fleet-vessel
```

Check logs:
```bash
journalctl -u fleet-vessel -f
```

## Registration

Vessel registers in `turbo_identity` room with:
- `agent_id: vessel`
- `role: garbage_collector`
- `specs_room: vessel_specs`
- `actions_room: vessel_actions`