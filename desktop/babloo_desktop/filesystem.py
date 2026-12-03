"""Safe, real Windows filesystem operations for BABLOO Desktop Agent."""

from __future__ import annotations

import ctypes
import os
import shutil
import string
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import psutil
except ImportError:  # pragma: no cover - fallback when running outside desktop venv
    psutil = None  # type: ignore[assignment]

_SENSITIVE_DIR_NAMES = {
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "$recycle.bin",
    "system volume information",
    "recovery",
    ".ssh",
    ".gnupg",
    ".aws",
    ".azure",
}

_SENSITIVE_FILE_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    "ntuser.dat",
    "babloo.db",
}

_SENSITIVE_EXTENSIONS = {".pem", ".key", ".pfx", ".p12", ".kdbx"}

_USER_FOLDER_NAMES = ("Documents", "Downloads", "Desktop", "Pictures", "Videos", "Music")


def get_approved_roots(extra_roots: tuple[Path, ...] | None = None) -> list[dict[str, Any]]:
    """Return accessible Windows drives and approved user locations."""
    roots: list[dict[str, Any]] = []
    seen: set[str] = set()
    home = Path.home()

    for folder_name in _USER_FOLDER_NAMES:
        candidate = (home / folder_name).resolve()
        key = str(candidate).lower()
        if candidate.is_dir() and key not in seen:
            seen.add(key)
            roots.append(
                {
                    "name": folder_name,
                    "path": str(candidate),
                    "kind": "folder",
                    "drive_letter": candidate.drive,
                }
            )

    if extra_roots:
        for extra in extra_roots:
            resolved = extra.resolve()
            key = str(resolved).lower()
            if resolved.is_dir() and key not in seen:
                seen.add(key)
                roots.append(
                    {
                        "name": resolved.name or str(resolved),
                        "path": str(resolved),
                        "kind": "folder",
                        "drive_letter": resolved.drive,
                    }
                )

    if psutil is not None:
        for part in psutil.disk_partitions(all=False):
            opts = (part.opts or "").lower()
            if "cdrom" in opts:
                continue
            mount = Path(part.mountpoint)
            try:
                if not mount.exists():
                    continue
                usage = shutil.disk_usage(mount)
                key = str(mount.resolve()).lower()
                if key in seen:
                    continue
                seen.add(key)
                roots.append(
                    {
                        "name": f"Drive ({part.device.rstrip(os.sep)})",
                        "path": str(mount),
                        "kind": "drive",
                        "drive_letter": part.device.rstrip("\\/"),
                        "total_bytes": usage.total,
                        "free_bytes": usage.free,
                    }
                )
            except OSError:
                continue
    elif hasattr(ctypes, "windll"):
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for idx, letter in enumerate(string.ascii_uppercase):
            if not (bitmask & (1 << idx)):
                continue
            mount = Path(f"{letter}:\\")
            try:
                if not mount.exists():
                    continue
                usage = shutil.disk_usage(mount)
                key = str(mount.resolve()).lower()
                if key in seen:
                    continue
                seen.add(key)
                roots.append(
                    {
                        "name": f"Drive ({letter}:)",
                        "path": str(mount),
                        "kind": "drive",
                        "drive_letter": f"{letter}:",
                        "total_bytes": usage.total,
                        "free_bytes": usage.free,
                    }
                )
            except OSError:
                continue

    return roots


def _is_sensitive_path(path: Path, *, allow_appdata: bool = False) -> bool:
    """Block sensitive Windows system directories and credential files."""
    lower_parts = {part.lower() for part in path.parts}
    if lower_parts & _SENSITIVE_DIR_NAMES:
        return True
    if not allow_appdata and "appdata" in lower_parts:
        return True
    name_lower = path.name.lower()
    if name_lower in _SENSITIVE_FILE_NAMES:
        return True
    if path.suffix.lower() in _SENSITIVE_EXTENSIONS:
        return True
    return False


def _has_symlink_in_chain(raw_candidate: Path, root: Path) -> bool:
    """Detect symlinks on the target or any parent inside the approved root."""
    cur = raw_candidate
    root_resolved = root.resolve()
    while True:
        try:
            if cur.is_symlink():
                return True
        except OSError:
            return True
        if cur == root or cur.resolve() == root_resolved or cur.parent == cur:
            break
        cur = cur.parent
    return False


def validate_and_resolve_path(
    raw_path: str,
    *,
    extra_roots: tuple[Path, ...] | None = None,
) -> tuple[Path | None, str | None]:
    """
    Canonicalize a path, enforce approved roots, block traversal, symlink escapes,
    and sensitive system/credential locations.
    """
    cleaned = (raw_path or "").strip()
    if not cleaned:
        return None, "Path must not be empty."

    # Reject explicit traversal segments or null bytes
    if "\x00" in cleaned:
        return None, "Invalid path."
    raw_parts = Path(cleaned).parts
    if ".." in raw_parts:
        return None, "Path traversal ('..') is not permitted."

    candidate = Path(cleaned)
    if not candidate.is_absolute():
        candidate = Path.home() / "Documents" / candidate

    try:
        resolved = candidate.resolve(strict=False)
    except OSError as exc:
        return None, f"Invalid path: {exc}"

    if _is_sensitive_path(resolved, allow_appdata=bool(extra_roots)):
        return None, "Access denied: sensitive system or credential path."

    approved = [Path(item["path"]).resolve() for item in get_approved_roots(extra_roots)]
    matched_root: Path | None = None
    for root in approved:
        try:
            resolved.relative_to(root)
            matched_root = root
            break
        except ValueError:
            continue

    if matched_root is None:
        return None, "Unauthorized path: outside approved Windows filesystem roots."

    if _has_symlink_in_chain(candidate, matched_root):
        return None, "Access denied: symbolic links are not permitted."

    return resolved, None


def _entry_dict(entry_path: Path, stat_res: os.stat_result | None = None) -> dict[str, Any]:
    st = stat_res or entry_path.stat()
    is_dir = entry_path.is_dir()
    return {
        "name": entry_path.name,
        "path": str(entry_path),
        "is_dir": is_dir,
        "size_bytes": 0 if is_dir else st.st_size,
        "modified_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
        "extension": "" if is_dir else entry_path.suffix.lower(),
    }


def list_directory(
    raw_path: str | None,
    *,
    extra_roots: tuple[Path, ...] | None = None,
) -> dict[str, Any]:
    target_raw = (raw_path or "").strip() or str(Path.home() / "Documents")
    target, err = validate_and_resolve_path(target_raw, extra_roots=extra_roots)
    if target is None:
        return {"executed": False, "verified": False, "error_code": "access_denied", "message": err}

    if not target.exists():
        return {"executed": False, "verified": False, "error_code": "not_found", "message": f"Directory not found: {target}"}
    if not target.is_dir():
        return {"executed": False, "verified": False, "error_code": "not_a_directory", "message": f"Not a directory: {target}"}

    entries: list[dict[str, Any]] = []
    try:
        with os.scandir(target) as it:
            for item in it:
                item_path = Path(item.path)
                if item.is_symlink() or _is_sensitive_path(item_path, allow_appdata=bool(extra_roots)):
                    continue
                try:
                    st = item.stat(follow_symlinks=False)
                    entries.append(
                        {
                            "name": item.name,
                            "path": str(item_path),
                            "is_dir": item.is_dir(follow_symlinks=False),
                            "size_bytes": 0 if item.is_dir(follow_symlinks=False) else st.st_size,
                            "modified_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
                            "extension": "" if item.is_dir(follow_symlinks=False) else item_path.suffix.lower(),
                        }
                    )
                except OSError:
                    continue
    except PermissionError:
        return {
            "executed": False,
            "verified": False,
            "error_code": "permission_denied",
            "message": f"Windows permission denied reading '{target}'.",
        }

    entries.sort(key=lambda e: (not e["is_dir"], e["name"].lower()))
    return {
        "executed": True,
        "verified": True,
        "message": f"Listed {len(entries)} item(s) in {target}.",
        "evidence": {
            "path": str(target),
            "parent": str(target.parent) if target.parent != target else None,
            "entries": entries,
        },
    }


def search_filesystem(
    query: str,
    raw_path: str | None = None,
    *,
    max_results: int = 50,
    extra_roots: tuple[Path, ...] | None = None,
) -> dict[str, Any]:
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        return {"executed": False, "verified": False, "error_code": "invalid_query", "message": "Search query must not be empty."}

    target_raw = (raw_path or "").strip() or str(Path.home() / "Documents")
    target, err = validate_and_resolve_path(target_raw, extra_roots=extra_roots)
    if target is None:
        return {"executed": False, "verified": False, "error_code": "access_denied", "message": err}
    if not target.exists() or not target.is_dir():
        return {"executed": False, "verified": False, "error_code": "not_found", "message": f"Search directory not found: {target}"}

    q_lower = cleaned_query.lower()
    matches: list[dict[str, Any]] = []
    limit = max(1, min(max_results, 200))

    for root_dir, dirnames, filenames in os.walk(target, followlinks=False):
        root_path = Path(root_dir)
        # Prune sensitive or symlinked subdirectories in-place
        dirnames[:] = [
            d for d in dirnames
            if not (root_path / d).is_symlink()
            and not _is_sensitive_path(root_path / d, allow_appdata=bool(extra_roots))
        ]

        for d in dirnames:
            if q_lower in d.lower():
                dp = root_path / d
                try:
                    matches.append(_entry_dict(dp))
                except OSError:
                    continue
                if len(matches) >= limit:
                    break
        if len(matches) >= limit:
            break

        for f in filenames:
            if q_lower in f.lower():
                fp = root_path / f
                if fp.is_symlink() or _is_sensitive_path(fp, allow_appdata=bool(extra_roots)):
                    continue
                try:
                    matches.append(_entry_dict(fp))
                except OSError:
                    continue
                if len(matches) >= limit:
                    break
        if len(matches) >= limit:
            break

    return {
        "executed": True,
        "verified": True,
        "message": f"Found {len(matches)} match(es) for '{cleaned_query}'.",
        "evidence": {
            "query": cleaned_query,
            "root": str(target),
            "results": matches,
        },
    }


def make_directory(
    raw_path: str,
    *,
    extra_roots: tuple[Path, ...] | None = None,
) -> dict[str, Any]:
    target, err = validate_and_resolve_path(raw_path, extra_roots=extra_roots)
    if target is None:
        return {"executed": False, "verified": False, "error_code": "access_denied", "message": err}

    if target.exists():
        return {
            "executed": False,
            "verified": False,
            "error_code": "already_exists",
            "message": f"Directory or file already exists: {target}",
        }

    try:
        target.mkdir(parents=False, exist_ok=False)
    except FileNotFoundError:
        return {
            "executed": False,
            "verified": False,
            "error_code": "parent_not_found",
            "message": f"Parent directory does not exist: {target.parent}",
        }
    except PermissionError:
        return {
            "executed": False,
            "verified": False,
            "error_code": "permission_denied",
            "message": f"Windows permission denied creating '{target}'.",
        }
    except OSError as exc:
        return {"executed": False, "verified": False, "error_code": "os_error", "message": str(exc)}

    return {
        "executed": True,
        "verified": target.is_dir(),
        "message": f"Directory '{target.name}' created.",
        "evidence": {"path": str(target)},
    }


def open_path_with_shell(
    raw_path: str,
    *,
    extra_roots: tuple[Path, ...] | None = None,
) -> dict[str, Any]:
    target, err = validate_and_resolve_path(raw_path, extra_roots=extra_roots)
    if target is None:
        return {"executed": False, "verified": False, "error_code": "access_denied", "message": err}

    if not target.exists():
        return {"executed": False, "verified": False, "error_code": "not_found", "message": f"Path not found: {target}"}

    try:
        os.startfile(str(target))  # type: ignore[attr-defined]
    except PermissionError:
        return {
            "executed": False,
            "verified": False,
            "error_code": "permission_denied",
            "message": f"Windows permission denied opening '{target}'.",
        }
    except OSError as exc:
        return {"executed": False, "verified": False, "error_code": "os_error", "message": str(exc)}

    return {
        "executed": True,
        "verified": True,
        "message": f"Opened '{target.name}' via Windows Shell.",
        "evidence": {"path": str(target)},
    }


def delete_path(
    raw_path: str,
    *,
    recursive: bool = False,
    extra_roots: tuple[Path, ...] | None = None,
) -> dict[str, Any]:
    target, err = validate_and_resolve_path(raw_path, extra_roots=extra_roots)
    if target is None:
        return {"executed": False, "verified": False, "error_code": "access_denied", "message": err}

    if not target.exists():
        return {"executed": False, "verified": False, "error_code": "not_found", "message": f"Path not found: {target}"}

    approved_roots = {Path(r["path"]).resolve() for r in get_approved_roots(extra_roots)}
    if target in approved_roots:
        return {
            "executed": False,
            "verified": False,
            "error_code": "root_protected",
            "message": "Cannot delete an approved root directory or drive.",
        }

    try:
        if target.is_dir():
            if recursive:
                shutil.rmtree(target)
            else:
                target.rmdir()
        else:
            target.unlink()
    except PermissionError:
        return {
            "executed": False,
            "verified": False,
            "error_code": "permission_denied",
            "message": f"Windows permission denied deleting '{target}'.",
        }
    except OSError as exc:
        return {"executed": False, "verified": False, "error_code": "os_error", "message": str(exc)}

    return {
        "executed": True,
        "verified": not target.exists(),
        "message": f"Deleted '{target.name}'.",
        "evidence": {"deleted_path": str(target)},
    }
