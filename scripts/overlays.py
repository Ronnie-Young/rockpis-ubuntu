#!/usr/bin/env python3
"""Produce the complete set of V1.3 opt-in overlays during assembly."""
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, 'hardware')
from profiles import profiles

dest = Path('work/overlays')
dest.mkdir(exist_ok=True)
for name, profile in profiles.items():
    src = '/dts-v1/;\n/plugin/;\n' + profile.source + '\n'
    subprocess.run(['dtc', '-@', '-I', 'dts', '-O', 'dtb', '-o', dest/(name+'.dtbo'), '-'],
                   text=True, input=src, check=True)
print('Compiled', len(profiles), 'V1.3 device tree overlays')
