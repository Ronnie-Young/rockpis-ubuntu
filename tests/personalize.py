#!/usr/bin/env python3
import secrets
import sys
from pathlib import Path

sys.path.insert(0, 'scripts')
from personalize import seed_offset, password_record

with Path(sys.argv[1]).open('rb') as f:
    key=seed_offset(f, 'rock.pub')
    pwd=seed_offset(f, 'rock.pwd')
    if abs(key-pwd)<2048:
        raise ValueError('FAT seed files overlap')
    print('PASS blank rock.pub and rock.pwd at',key,pwd)
probe=secrets.token_urlsafe(18)
if probe.encode() in password_record(probe):
    raise ValueError('plaintext in seed')
print('PASS local password record format')
