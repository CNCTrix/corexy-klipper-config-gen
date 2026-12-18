import os

# Check both generate.py files
for path in ['generate.py', 'docs/generate.py']:
    full_path = os.path.join('G:\\Projects\\corexy-klipper-config-gen', path)
    if os.path.exists(full_path):
        with open(full_path, 'r') as f:
            content = f.read()
        has_import = 'from corexycfg.flags import FLAGS' in content
        lines = content.split('\n')
        print(f"{path}:")
        print(f"  Has 'from corexycfg.flags import FLAGS': {has_import}")
        if has_import:
            for i, line in enumerate(lines, 1):
                if 'from corexycfg.flags import FLAGS' in line:
                    print(f"  Line {i}: {line}")
    else:
        print(f"{path}: NOT FOUND")