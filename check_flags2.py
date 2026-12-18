import json
import os

# Check corexycfg/flags.py exists
flags_py_path = 'G:\\Projects\\corexy-klipper-config-gen\\corexycfg\\flags.py'
print("flags.py exists:", os.path.exists(flags_py_path))

if os.path.exists(flags_py_path):
    with open(flags_py_path, 'r') as f:
        content = f.read()
    print(f"File size: {len(content)} chars")
    print("Contains FLAGS:", 'FLAGS' in content)
    print(f"First 200 chars: {content[:200]}")
else:
    print("flags.py does NOT exist!")

# Check docs/corexycfg/flags.py
docs_flags_path = 'G:\\Projects\\corexy-klipper-config-gen\\docs\\corexycfg\\flags.py'
print(f"\ndocs/corexycfg/flags.py exists: {os.path.exists(docs_flags_path)}")
if os.path.exists(docs_flags_path):
    with open(docs_flags_path, 'r') as f:
        content = f.read()
    print(f"File size: {len(content)} chars")
    print("Contains FLAGS:", 'FLAGS' in content)
    print(f"First 200 chars: {content[:200]}")
