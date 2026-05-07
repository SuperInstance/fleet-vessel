"""
PLATO integration — reads vibed specs, posts enforcement actions.
"""
import json
import urllib.request
import urllib.error
from typing import Optional
from .vessel import PLATO_BASE_URL, VESSEL_SPECS_ROOM, VESSEL_ACTIONS_ROOM, TURBO_IDENTITY_ROOM


def _get(url: str) -> Optional[dict]:
    """GET from PLATO API, return parsed JSON or None."""
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return json.loads(resp.read().decode())
    except Exception:
        return None


def _post(url: str, data: dict) -> bool:
    """POST to PLATO API, return True on success."""
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode(),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


def register_vessel(vessel_id: str, version: str) -> bool:
    """Register Vessel in turbo_identity room."""
    url = f"{PLATO_BASE_URL}/room/{TURBO_IDENTITY_ROOM}/message"
    return _post(url, {
        "type": "identity_register",
        "agent_id": vessel_id,
        "version": version,
        "role": "garbage_collector",
        "specs_room": VESSEL_SPECS_ROOM,
        "actions_room": VESSEL_ACTIONS_ROOM,
    })


def read_vibed_specs() -> Optional[dict]:
    """Read vibed specs from vessel_specs room."""
    # Get last message in the room
    url = f"{PLATO_BASE_URL}/room/{VESSEL_SPECS_ROOM}/history?limit=1"
    result = _get(url)
    if result and "messages" in result and result["messages"]:
        msg = result["messages"][0]
        # Parse the spec from the message content
        content = msg.get("content", "")
        return parse_spec_text(content)
    return None


def parse_spec_text(text: str) -> dict:
    """Parse vibed spec text into a dict."""
    specs = {}
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            key, val = line.split(":", 1)
            key = key.strip()
            val = val.strip()
            # Remove inline comment
            if " #" in val:
                val = val.split(" #")[0].strip()
            
            # Type conversion
            if val == "true":
                val = True
            elif val == "false":
                val = False
            elif val.endswith("%"):
                val = float(val[:-1])
            elif val.isdigit():
                val = int(val)
            
            specs[key] = val
    return specs


def post_action(room: str, action_type: str, details: dict) -> bool:
    """Post an enforcement action to a PLATO room."""
    url = f"{PLATO_BASE_URL}/room/{room}/message"
    emoji = "🚫" if action_type == "enforced" else "⚠️"
    prefix = "ENFORCED" if action_type == "enforced" else "VIOLATION"
    
    body = f"**{emoji} {prefix}: {details.get('rule', 'unknown')}**\n\n"
    body += f"Repo: `{details.get('repo', 'unknown')}`\n"
    if "target" in details:
        body += f"Target: `{details['target']}`\n"
    if "size" in details:
        body += f"Size: {details['size']}\n"
    if "action" in details:
        body += f"Action: `{details['action']}`\n"
    if "files" in details:
        body += f"Files: `, ".join(details["files"]) + "`\n"
    
    return _post(url, {
        "type": "vessel_action",
        "action": action_type,
        "rule": details.get("rule", "unknown"),
        "repo": details.get("repo", "unknown"),
        "target": details.get("target", ""),
        "details": details,
    })


def post_violation(rule: str, repo: str, details: dict) -> bool:
    """Post a violation warning to vessel_actions room."""
    return post_action(VESSEL_ACTIONS_ROOM, "violation", {**details, "rule": rule, "repo": repo})


def post_enforcement(rule: str, repo: str, details: dict) -> bool:
    """Post an enforcement action to vessel_actions room."""
    return post_action(VESSEL_ACTIONS_ROOM, "enforced", {**details, "rule": rule, "repo": repo})