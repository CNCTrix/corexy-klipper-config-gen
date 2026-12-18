import json

for path in [
    'G:\\Projects\\corexy-klipper-config-gen\\corexycfg\\flags.py',
    'G:\\Projects\\corexy-klipper-config-gen\\docs\\corexycfg\\flags.py',
]:
    try:
        with open(path, 'r') as f:
            c = f.read()
        print(f'{path}:')
        print(f'  Exists: True')
        print(f'  Size: {len(c)} chars')
        print(f'  Contains FLAGS: {\'FLAGS\' in c}')
        print(f'  First 100 chars: {content[:200]}')
    except FileNotFoundError:
        print(f'{path}: NOT FOUND')
    print()
