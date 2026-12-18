import json

with open('G:\\Projects\\corexy-klipper-config-gen\\corexycfg\\flags.py', 'r') as f:
    content = f.read()

print(f'File size: {len(content)} chars')
print(f'Contains FLAGS: {\"FLAGS\" in content}')
print(f'First 200 chars: {content[:200]}')
print(f'Last 200 chars: {content[-200:]}')

# Check if FLAGS is actually assigned (not just annotated)
import re
match = re.search(r'^FLAGS\s*=', content, re.MULTILINE)
print(f'FLAGS assignment found: {match is not None}')
if match:
    print(f'FLAGS assignment line: {match.group(0)}')

# Check for FLAGS = { ... } pattern
if 'FLAGS =' in content:
    print('FLAGS = found')
    # Find where FLAGS dict starts and ends
    idx = content.find('FLAGS = {')
    if idx >= 0:
        print(f'FLAGS = {{ found at position {idx}}')
        # Find matching closing brace
        depth = 0
        in_string = False
        escape = False
        for i in range(idx, len(content)):
            ch = content[i]
            if in_string:
                if ch == '\\' and not escape:
                    escape = True
                elif ch == '"':
                    in_string = False
                else:
                    escape = False
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    print(f'FLAGS dict ends at position {i}')
                    print(f'Dict content length: {i - idx + 1} chars')
                    break