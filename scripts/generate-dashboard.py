import json
from pathlib import Path

metrics = ['model_accuracy', 'records_processed_total', 'retrain_count_total', 'distribution_drift_detected', 'feature_added', 'feature_removed', 'datalake_unavailable', 'response_delay_seconds']
panels = [{'id': 1, 'type': 'text', 'title': 'Activity exporter pending', 'gridPos': {'x': 0, 'y': 0, 'w': 24, 'h': 3}, 'options': {'mode': 'markdown', 'content': 'Add the real /metrics target to monitoring/targets/model.json. Empty metric panels are expected until the application exists. Retraining must be implemented in the application or orchestration workflow.'}}]
for i, metric in enumerate(metrics):
    panels.append({'id': i+2, 'type': 'timeseries', 'title': metric, 'datasource': {'type': 'prometheus', 'uid': 'prometheus'}, 'gridPos': {'x': (i%2)*12, 'y': 3+(i//2)*8, 'w': 12, 'h': 8}, 'targets': [{'expr': metric, 'refId': 'A'}]})
Path('monitoring/grafana/dashboard.json').write_text(json.dumps({'uid': 'mlops-activity', 'title': 'MLOps activity readiness', 'schemaVersion': 39, 'version': 1, 'refresh': '15s', 'time': {'from': 'now-30m', 'to': 'now'}, 'panels': panels}, indent=2))
