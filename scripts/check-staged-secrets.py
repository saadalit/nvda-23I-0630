"""Check staged paths/content without printing sensitive matches."""
import re
import subprocess
from pathlib import PurePosixPath

paths = subprocess.check_output(['git', 'diff', '--cached', '--name-only', '-z']).decode().split('\0')
patterns = [rb'(?:AKIA|ASIA)[A-Z0-9]{16}', rb'https://hooks\.slack\.com/services/[A-Za-z0-9/]+', rb'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----']
for name in filter(None, paths):
    path = PurePosixPath(name)
    if path.name in {'.env', 'passwords.json', 'credentials', 'hosts.yml'} or path.suffix == '.pem' or any(part in {'.cache', '.terraform', 'secrets', 'reports'} for part in path.parts):
        raise SystemExit('Forbidden staged path: '+name)
    content = subprocess.check_output(['git', 'show', ':'+name])
    if any(re.search(pattern, content) for pattern in patterns):
        raise SystemExit('Possible secret in staged file: '+name)
print('PASS: staged files exclude local credentials, caches and common secret formats')
