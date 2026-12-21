#!/usr/bin/env python3
"""Exercise OpenSSH's interactive forced password change on the isolated test copy."""
import os
from pathlib import Path
import re
import secrets
import select
import subprocess
import sys
import time

if not Path('/run/test-copy').is_file() or os.readlink('/proc/self/ns/net') == os.readlink('/proc/1/ns/net'):
    raise SystemExit('requires a temporary test copy in a private network namespace')
new = ('Test-' + secrets.token_urlsafe(21) + '3!').encode()
steps = [(rb'(?:current|old)\)?(?: unix)? password:\s*$', b'rock'),
         (rb'new(?: unix)? password:\s*$', new),
         (rb'(?:retype|repeat|confirm) new(?: unix)? password:\s*$', new)]
args = [arg for arg in sys.argv[1:] if arg != '-T']
command = ['ssh', *args, '-tt', '-o', 'PreferredAuthentications=password',
           '-o', 'PubkeyAuthentication=no', '-o', 'NumberOfPasswordPrompts=1', 'rock@127.0.0.1']
# SSH_ASKPASS supplies only the initial SSH login. The remote PTY must prompt
# for the old password and the replacement before granting a session.
with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                      stderr=subprocess.STDOUT) as process:
    try:
        deadline = time.monotonic()+45
        for idx, (prompt, answer) in enumerate(steps):
            buf = b''
            while not re.search(prompt, buf, re.I):
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([process.stdout], [], [], remaining)[0]:
                    raise TimeoutError(f'expected password change prompt {idx+1}')
                block = os.read(process.stdout.fileno(),4096)
                if not block:
                    raise RuntimeError(f'SSH ended before password change prompt {idx+1}')
                buf = (buf+block)[-2048:]
            process.stdin.write(answer+b'\n')
            process.stdin.flush()
            print('Received password change prompt', idx+1, flush=True)
        # Some PAM stacks disconnect after changing the password. The caller
        # verifies the shadow expiry and logs in again with the new credential.
        process.communicate(timeout=20)
    finally:
        if process.poll() is None:
            process.kill()
Path('/run/pass').write_bytes(new+b'\n')
