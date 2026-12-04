import ast
import json
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for path in (root/'scripts').glob('*.py'):
    ast.parse(path.read_text())
for path in (root/'scripts').glob('*.sh'):
    subprocess.run(['bash', '-n', str(path)], check=True)
for path in (root/'monitoring').rglob('*.json'):
    json.loads(path.read_text())
import yaml
for directory in ['.github', 'monitoring', 'kubernetes', 'helm']:
    for path in (root/directory).rglob('*.y*ml'):
        if directory == 'helm' and 'templates' in path.parts:
            continue
        list(yaml.safe_load_all(path.read_text()))
print('PASS: Python/shell syntax, JSON, and YAML configurations')
