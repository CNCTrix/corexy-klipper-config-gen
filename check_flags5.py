import json
import os

# Check corexycfg/flags.py
path1 = 'G:\\Projects\\corexy-klipper-config-gen\\corexycfg\\flags.py'
# Check docs/corexycfg/flags.py  
path2 = 'G:\\Projects\\corexy-klipper-config-gen\\docs\\corexycfg\\flags.py'

for p in [path1, path2]:
    print(f'{p}: exists={os.path.exists(p)}')
    if os.path.exists(p):
        with open(p, 'r') as f:
            c = f.read()
        print(f'  Size: {len(content)} chars')
        print(f'  Contains FLAGS: {\'FLAGS\' in c}')
        print(f'  First 100 chars: {content[:200]}')