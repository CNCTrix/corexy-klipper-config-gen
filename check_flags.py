import json

with open('G:\\Projects\\corexy-klipper-config-gen\\corexycfg\\flags.py', 'r') as f:
    content = f.read()

print('File size:', len(content), 'chars')
print('Contains FLAGS:', 'FLAGS' in content)
print('First 200 chars:')
print(content[:200])

# Check if FLAGS is assigned (not just annotated)
if 'FLAGS =' in content:
    print('FLAGS = found')
    # Find where FLAGS dict starts and ends
    idx = content.find('FLAGS = {')
    if idx >= 0:
        print('FLAGS = { found at position', idx)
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
                depth = depth + 1
            elif ch == '}':
                depth = depth - 1
                if depth == 0:
                    print('Dict ends at position', i)
                    print('Dict content length:', i - idx + 1, 'chars')
                    break