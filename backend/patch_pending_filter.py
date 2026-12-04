from pathlib import Path

path = Path("app/api/v1/routers.py")
source = path.read_text(encoding="utf-8")

old = '''    _ = current_device
    items = await list_pending_confirmations(db)
    return [
'''

new = '''    is_admin = (
        "device:manage" in current_device.granted_scopes
        or "*" in current_device.granted_scopes
    )
    items = await list_pending_confirmations(db)

    # Only the originating device or an authorized admin can view a confirmation.
    if not is_admin:
        items = [
            item for item in items
            if item.source_device_id == current_device.id
        ]

    return [
'''

if old not in source:
    raise SystemExit("PATCH ABORTED: Expected code not found. No changes made.")

backup = path.with_suffix(".py.before_pending_filter.bak")
backup.write_text(source, encoding="utf-8")
path.write_text(source.replace(old, new, 1), encoding="utf-8")

print("PATCH APPLIED")
print(f"Backup: {backup}")
