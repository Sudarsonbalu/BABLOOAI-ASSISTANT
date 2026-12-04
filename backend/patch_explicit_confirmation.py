from pathlib import Path

path = Path("app/security/autonomy.py")
source = path.read_text(encoding="utf-8")

anchor = '''    if cfg.emergency_halted:
        return False, False, "Emergency Stop is active. Resume autonomy in Security Center before executing actions."

    # Safety invariant: irreversible actions and financial transactions ALWAYS require explicit confirmation.
'''

replacement = '''    if cfg.emergency_halted:
        return False, False, "Emergency Stop is active. Resume autonomy in Security Center before executing actions."

    # Explicit action-level confirmation is a hard safety requirement.
    # No-Prompt Mode must never override this policy.
    if policy.requires_confirmation:
        return True, True, "This action explicitly requires user confirmation."

    # Safety invariant: irreversible actions and financial transactions ALWAYS require explicit confirmation.
'''

if anchor not in source:
    raise SystemExit("PATCH ABORTED: Expected code not found. No changes made.")

backup = path.with_name("autonomy.py.before_explicit_confirmation_fix.bak")
backup.write_text(source, encoding="utf-8")
path.write_text(source.replace(anchor, replacement, 1), encoding="utf-8")

print("PATCH APPLIED")
print(f"Backup: {backup}")
