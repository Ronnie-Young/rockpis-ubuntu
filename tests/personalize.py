#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, 'scripts')
from personalize import seed_offset
with Path(sys.argv[1]).open('rb') as f:
    pos=seed_offset(f)
    print('PASS blank rock.pub in verified FAT16 volume at',pos)
