"""Generate local secrets once. Never print them."""
from pathlib import Path
import secrets
import json

root = Path(__file__).resolve().parents[1]
(root / 'secrets').mkdir(exist_ok=True)
env = root / '.env'
if not env.exists():
    env.write_text('GRAFANA_PASSWORD=' + secrets.token_urlsafe(24) + '\nPOSTGRES_PASSWORD=' + secrets.token_urlsafe(24) + '\nAIRFLOW_ADMIN_PASSWORD=' + secrets.token_urlsafe(24) + '\n')
    env.chmod(0o600)
values = dict(line.split('=', 1) for line in env.read_text().splitlines() if '=' in line)
config = root / 'airflow/config'
config.mkdir(parents=True, exist_ok=True)
(root / 'airflow/dags').mkdir(parents=True, exist_ok=True)
(config / 'passwords.json').write_text(json.dumps({'admin': values['AIRFLOW_ADMIN_PASSWORD']}))
