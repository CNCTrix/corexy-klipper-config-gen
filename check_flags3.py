import json

with open('G:\\Projects\\corexy-klipper-config-gen\\corexycfg\\flags.py', 'r') as f:
    content = f.read()

print(f"File size: {len(content)} chars")
print(f"Contains 'FLAGS' : { 'FLAGS' in content }")
print(f"Contains 'FLAGS =' : { 'FLAGS =' in content }")
print(f"First 200 chars: {content[:200]}")
print(f"Last 200 chars: {content[-200:]}")