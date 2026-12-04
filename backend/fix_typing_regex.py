from pathlib import Path
import shutil

p = Path("app/agent/planner.py")
s = p.read_text(encoding="utf-8")

start = s.find("# Explicit Notepad text-entry commands:")
end = s.find("    clauses = [part.strip()", start)

if start < 0 or end < 0:
    raise SystemExit("Typing planner block not found. No changes made.")

backup = p.with_suffix(".py.regexfix.bak")
shutil.copy2(p, backup)

block = s[start:end]
block = block.replace("\\\\", "\\")

s = s[:start] + block + s[end:]
p.write_text(s, encoding="utf-8")

print("Planner regex escaping fixed.")
print("Backup:", backup)
