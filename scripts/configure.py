"""Generate local secrets once. Never print them."""
from pathlib import Path
import secrets
import json

root = Path(__file__).resolve().parents[1]
(root / 'secrets').mkdir(exist_ok=True)
env = root / '.env'
lines = env.read_text(encoding="utf-8").splitlines() if env.exists() else []
values = dict(line.split("=", 1) for line in lines if "=" in line and not line.lstrip().startswith("#"))
defaults = {"GRAFANA_PASSWORD": "admin", "POSTGRES_PASSWORD": "generate-with-scripts-configure.py",
            "AIRFLOW_ADMIN_PASSWORD": "generate-with-scripts-configure.py"}
changed = {}
for key, placeholder in defaults.items():
    if values.get(key) in (None, "", placeholder):
        changed[key] = values[key] = secrets.token_urlsafe(24)
if changed:
    lines = [line for line in lines if line.split("=", 1)[0] not in changed]
    lines.extend(f"{key}={value}" for key, value in changed.items())
    env.write_text("\n".join(lines) + "\n", encoding="utf-8")
    env.chmod(0o600)
config = root / 'airflow/config'
config.mkdir(parents=True, exist_ok=True)
(root / 'airflow/dags').mkdir(parents=True, exist_ok=True)
(config / 'passwords.json').write_text(json.dumps({'admin': values['AIRFLOW_ADMIN_PASSWORD']}), encoding="utf-8")
