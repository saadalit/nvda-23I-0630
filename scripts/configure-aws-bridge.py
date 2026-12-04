"""Reuse Windows browser login from WSL without copying access keys."""
import configparser
from pathlib import Path

path = Path.home()/'.aws/config'
path.parent.mkdir(exist_ok=True)
parser = configparser.RawConfigParser()
if path.exists():
    parser.read(path)
    backup = path.with_name('config.before-mlops-bridge')
    if not backup.exists():
        backup.write_bytes(path.read_bytes())
section = 'profile mlops-activity'
if not parser.has_section(section):
    parser.add_section(section)
parser.set(section, 'region', 'ap-southeast-2')
parser.set(section, 'output', 'json')
parser.set(section, 'cli_pager', '')
parser.set(section, 'credential_process', '/mnt/c/Users/HP/AppData/Local/Programs/Amazon/AWSCLIV2/aws.exe configure export-credentials --profile mlops-activity --format process')
with path.open('w') as stream:
    parser.write(stream)
path.chmod(0o600)
print('WSL mlops-activity profile configured to use Windows browser login.')
