"""
Enforcement engine — enforces vibed specs against the fleet.
"""
import os
import shutil
import subprocess
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional
from .vessel import REPOS_DIR, LOCAL_SPECS_FILE
from .plato import post_violation, post_enforcement


# Files we refuse to let into git
FORBIDDEN_GIT_PATTERNS = {
    ".log": "log_files_in_git",
    ".env": ".env_in_git",
    "node_modules": "node_modules_in_git",
}


def get_disk_usage() -> float:
    """Return current disk usage percentage."""
    try:
        stat = os.statvfs("/")
        total = stat.f_blocks * stat.f_frsize
        free = stat.f_bfree * stat.f_frsize
        used = total - free
        return (used / total) * 100
    except Exception:
        return 0.0


def get_dir_size(path: Path) -> int:
    """Get directory size in bytes."""
    total = 0
    try:
        for entry in os.scandir(path):
            if entry.is_dir(follow_symlinks=True):
                total += get_dir_size(Path(entry.path))
            else:
                total += entry.stat().st_size
    except Exception:
        pass
    return total


def delete_path(path: Path) -> bool:
    """Delete a file or directory. Returns True on success."""
    try:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        return True
    except Exception as e:
        print(f"  [!] Failed to delete {path}: {e}")
        return False


def get_git_tracked_files(repo_path: Path) -> list:
    """Return list of git-tracked files in repo."""
    try:
        result = subprocess.run(
            ["git", "ls-files"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=30
        )
        return result.stdout.strip().split("\n") if result.returncode == 0 else []
    except Exception:
        return []


def get_git_tracked_size(repo_path: Path, pattern: str) -> int:
    """Get total size of git-tracked files matching pattern."""
    files = get_git_tracked_files(repo_path)
    total = 0
    for f in files:
        if pattern in f:
            p = repo_path / f
            if p.exists():
                total += p.stat().st_size
    return total


def enforce_disk_usage(specs: dict) -> list:
    """Check disk usage and clean if over threshold."""
    actions = []
    usage = get_disk_usage()
    max_pct = specs.get("disk_usage_max", 80)
    auto_clean_pct = max_pct + 5  # Clean at +5% over max
    
    if usage >= auto_clean_pct:
        print(f"  [!] Disk usage at {usage:.1f}%, running cleanup...")
        # Clean Rust targets
        cleaned = cleanup_rust_targets(specs)
        actions.extend(cleaned)
        
        # Clean node_modules
        cleaned = cleanup_node_modules(specs)
        actions.extend(cleaned)
    elif usage >= max_pct:
        print(f"  [!] Disk usage at {usage:.1f}%, warning...")
        actions.append({
            "rule": "disk_usage_max",
            "action": "warning",
            "usage": f"{usage:.1f}%",
            "target": "/"
        })
    
    return actions


def cleanup_rust_targets(specs: dict) -> list:
    """Clean large rust target directories."""
    actions = []
    max_mb = specs.get("rust_target_max_mb", 200)
    enforcement = specs.get("enforcement_level", "hard")
    
    if not REPOS_DIR.exists():
        return actions
    
    for repo in REPOS_DIR.iterdir():
        if not repo.is_dir():
            continue
        target_dir = repo / "target"
        if not target_dir.exists():
            continue
        
        size_mb = get_dir_size(target_dir) / (1024 * 1024)
        if size_mb > max_mb:
            rule = "rust_target_max_mb"
            details = {
                "target": str(target_dir),
                "size": f"{size_mb:.1f} MB (max: {max_mb} MB)"
            }
            
            if enforcement == "hard":
                print(f"  [X] Deleting {target_dir} ({size_mb:.1f} MB)")
                if delete_path(target_dir):
                    details["action"] = "deleted"
                    post_enforcement(rule, repo.name, details)
                    actions.append(details)
                else:
                    details["action"] = "delete_failed"
                    post_violation(rule, repo.name, details)
                    actions.append(details)
            else:
                print(f"  [!] {repo.name}/target is {size_mb:.1f} MB (max: {max_mb} MB)")
                details["action"] = "warning"
                post_violation(rule, repo.name, details)
                actions.append(details)
    
    return actions


def cleanup_node_modules(specs: dict) -> list:
    """Clean node_modules directories."""
    actions = []
    allowed = specs.get("node_modules_allowed", True)
    enforcement = specs.get("enforcement_level", "hard")
    
    if allowed:
        return actions
    
    if not REPOS_DIR.exists():
        return actions
    
    for repo in REPOS_DIR.iterdir():
        if not repo.is_dir():
            continue
        node_modules = repo / "node_modules"
        if not node_modules.exists():
            continue
        
        size_mb = get_dir_size(node_modules) / (1024 * 1024)
        rule = "node_modules_in_git"
        details = {
            "target": str(node_modules),
            "size": f"{size_mb:.1f} MB"
        }
        
        if enforcement == "hard":
            print(f"  [X] Deleting {node_modules} ({size_mb:.1f} MB)")
            if delete_path(node_modules):
                details["action"] = "deleted"
                post_enforcement(rule, repo.name, details)
                actions.append(details)
            else:
                details["action"] = "delete_failed"
                post_violation(rule, repo.name, details)
                actions.append(details)
        else:
            print(f"  [!] {repo.name}/node_modules is {size_mb:.1f} MB")
            details["action"] = "warning"
            post_violation(rule, repo.name, details)
            actions.append(details)
    
    return actions


def enforce_git_patterns(specs: dict) -> list:
    """Check for forbidden patterns in git-tracked files."""
    actions = []
    enforcement = specs.get("enforcement_level", "hard")
    
    # Check each pattern
    for pattern, rule_key in FORBIDDEN_GIT_PATTERNS.items():
        setting = specs.get(rule_key, "forbidden")
        if setting == "allowed":
            continue
        
        if not REPOS_DIR.exists():
            continue
        
        for repo in REPOS_DIR.iterdir():
            if not repo.is_dir():
                continue
            
            # Find git-tracked files matching pattern
            try:
                tracked = get_git_tracked_files(repo)
                violations = [f for f in tracked if pattern in f]
                
                if violations:
                    # Find actual paths
                    actual_files = [repo / f for f in violations if (repo / f).exists()]
                    size = sum(f.stat().st_size for f in actual_files if f.exists())
                    size_mb = size / (1024 * 1024)
                    
                    details = {
                        "files": violations[:10],  # Limit to first 10
                        "total_count": len(violations),
                        "total_size_mb": f"{size_mb:.2f}"
                    }
                    
                    if enforcement == "hard" and setting == "forbidden":
                        # Remove from git
                        for f in actual_files:
                            try:
                                subprocess.run(
                                    ["git", "rm", "--cached", str(f)],
                                    cwd=repo,
                                    capture_output=True,
                                    timeout=10
                                )
                                print(f"  [X] Removed {f} from git index")
                            except Exception:
                                pass
                        
                        details["action"] = "removed_from_git"
                        post_enforcement(rule_key, repo.name, details)
                        actions.append(details)
                    else:
                        details["action"] = "warning"
                        post_violation(rule_key, repo.name, details)
                        actions.append(details)
            except Exception as e:
                print(f"  [!] Error scanning {repo.name}: {e}")
    
    return actions


def compress_old_research(specs: dict) -> list:
    """Compress research sessions older than N days."""
    actions = []
    days = specs.get("research_compress_after_days", 7)
    enforcement = specs.get("enforcement_level", "hard")
    delete_after = specs.get("research_delete_after_days", 30)
    
    if not REPOS_DIR.exists():
        return actions
    
    research_dirs = []
    for repo in REPOS_DIR.iterdir():
        if not repo.is_dir():
            continue
        # Look for research/ directory
        research = repo / "research"
        if research.exists() and research.is_dir():
            research_dirs.append((repo.name, research))
        
        # Also check research/ at workspace root
        # and any month-based research dirs
    
    # Also check workspace root research
    root_research = REPOS_DIR.parent / "research"
    if root_research.exists():
        research_dirs.append(("workspace", root_research))
    
    now = datetime.now()
    for repo_name, research_path in research_dirs:
        if not research_path.exists():
            continue
        
        for item in research_path.iterdir():
            if not item.is_dir():
                continue
            
            # Check if it's a session dir (date pattern like 2026-05-01)
            try:
                # Get modification time
                mtime = datetime.fromtimestamp(item.stat().st_mtime)
                age_days = (now - mtime).days
                
                if age_days >= delete_after:
                    # Delete old compressed research
                    if enforcement == "hard":
                        print(f"  [X] Deleting old research: {item}")
                        if delete_path(item):
                            post_enforcement("research_delete_after_days", repo_name, {
                                "target": str(item),
                                "age_days": age_days,
                                "action": "deleted"
                            })
                elif age_days >= days:
                    # Compress it
                    summary_file = item / "SUMMARY.md"
                    if not summary_file.exists():
                        # Create summary from contents
                        contents = list(item.iterdir())
                        summary = f"# Research Session: {item.name}\n\n"
                        summary += f"Original: {item.name}\n"
                        summary += f"Compressed: {now.strftime('%Y-%m-%d')}\n"
                        summary += f"Age: {age_days} days\n\n"
                        summary += f"## Contents\n\n"
                        for c in contents:
                            summary += f"- {c.name}\n"
                        
                        summary_file.write_text(summary)
                        post_enforcement("research_compress_after_days", repo_name, {
                            "target": str(item),
                            "age_days": age_days,
                            "action": "compressed"
                        })
            except Exception as e:
                print(f"  [!] Error processing {item}: {e}")
    
    return actions


def run_enforcement(specs: dict) -> list:
    """Run all enforcement checks."""
    print("\n=== Vessel Enforcement Cycle ===")
    print(f"Time: {datetime.now().isoformat()}")
    print(f"Mode: {specs.get('enforcement_level', 'soft')}")
    print()
    
    all_actions = []
    
    # Disk usage
    print("[*] Checking disk usage...")
    all_actions.extend(enforce_disk_usage(specs))
    
    # Git patterns
    print("\n[*] Checking git hygiene...")
    all_actions.extend(enforce_git_patterns(specs))
    
    # Research compression
    print("\n[*] Checking old research...")
    all_actions.extend(compress_old_research(specs))
    
    print(f"\n=== Enforced {len(all_actions)} actions ===\n")
    return all_actions