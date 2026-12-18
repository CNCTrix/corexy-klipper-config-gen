import os

# Check both generate.py files
for path in ['generate.py', 'docs/generate.py']:
    full_path = os.path.join('G:\\Projects\\corexy-klipper-config-gen', path)
    if os.path.exists(full_path):
        with open(full_path, 'r') as f:
            content = f.read()
        has_flags = 'from corexycfg.flags import FLAGS' in content
        print(f"{path}: exists=True, has FLAGS import={has_import}")
    else:
        print(f"{path}: DOES NOT EXIST")