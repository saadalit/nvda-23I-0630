"""Send an explicitly requested firing/resolved test through Alertmanager."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import time
import urllib.request
import urllib.error
import uuid

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--alertmanager-url', default='http://localhost:9093', help='Alertmanager base URL')
parser.add_argument('--send', action='store_true', help='Explicitly authorize Slack test notifications')
parser.add_argument('--resolve-existing', action='store_true', help='Resolve a previously posted test without another firing notification')
args = parser.parse_args()
if not args.send:
    parser.error('--send is required because this test posts notifications to Slack')

base = args.alertmanager_url.rstrip('/')
def request(path, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(base+path, data=body, headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            content = response.read().decode()
    except urllib.error.HTTPError as error:
        raise RuntimeError(f'Alertmanager HTTP {error.code}: {error.read().decode()}') from error
    return json.loads(content) if content else None

def counters():
    with urllib.request.urlopen(base+'/metrics', timeout=15) as response:
        lines = response.read().decode().splitlines()
    result = {'completed_requests': 0.0, 'failed_requests': 0.0}
    for line in lines:
        if 'integration="slack"' not in line:
            continue
        if line.startswith('alertmanager_notification_requests_total{'):
            result['completed_requests'] += float(line.rsplit(' ', 1)[1])
        if line.startswith('alertmanager_notification_requests_failed_total{'):
            result['failed_requests'] += float(line.rsplit(' ', 1)[1])
    return result

def wait_for_successes(expected):
    deadline = time.monotonic()+150
    stable = 0
    while time.monotonic() < deadline:
        current = counters()
        successes = (current['completed_requests']-baseline['completed_requests']) - (current['failed_requests']-baseline['failed_requests'])
        stable = stable+1 if successes >= expected else 0
        if stable >= 2:
            return current
        time.sleep(2)
    raise TimeoutError('Slack notification was not acknowledged within 150 seconds; inspect Alertmanager logs')

status = request('/api/v2/status')
assert re.search(r'receiver:\s*[\"\']?slack', status['config']['original']), 'Slack receiver is not enabled'
existing = request('/api/v2/alerts')
if not args.resolve_existing:
    assert not existing, 'Other alerts exist; isolate this delivery check before sending'
baseline = counters()
now = datetime.now(timezone.utc)
def timestamp(value):
    return value.isoformat(timespec='milliseconds').replace('+00:00', 'Z')

alert = {
    'labels': {'alertname': 'MLOpsSlackDeliveryTest', 'severity': 'info', 'purpose': 'readiness-test', 'test_id': uuid.uuid4().hex[:8]},
    'annotations': {'summary': 'TEST ONLY: MLOps Slack readiness check. No production incident.'},
    'startsAt': timestamp(now),
    'endsAt': timestamp(now+timedelta(minutes=5)),
    'generatorURL': base,
}
report = {'test_id': alert['labels']['test_id'], 'alertname': alert['labels']['alertname'], 'baseline': baseline}
if args.resolve_existing:
    matches = [item for item in existing if item['labels'].get('alertname') == 'MLOpsSlackDeliveryTest' and item['labels'].get('purpose') == 'readiness-test']
    assert len(matches) == 1, 'Expected exactly one existing readiness test'
    alert = {key: matches[0][key] for key in ['labels', 'annotations', 'startsAt', 'endsAt']}
    report = {'test_id': alert['labels']['test_id'], 'alertname': alert['labels']['alertname'], 'baseline': baseline, 'firing_accepted': True}
report_path = Path(__file__).resolve().parents[1]/'reports/slack-delivery-test.json'
report_path.parent.mkdir(exist_ok=True)
posted = resolved = False
try:
    if not args.resolve_existing:
        request('/api/v2/alerts', [alert])
        posted = True
        print('Posted labeled FIRING test to Alertmanager; waiting for Slack acknowledgement.', flush=True)
        report['after_firing'] = wait_for_successes(1)
        report['firing_accepted_at'] = datetime.now(timezone.utc).isoformat()
        print('PASS: Slack accepted the FIRING notification.', flush=True)
    alert['endsAt'] = timestamp(datetime.now(timezone.utc))
    request('/api/v2/alerts', [alert])
    resolved = True
    print('Test resolved in Alertmanager; waiting for the resolved notification.', flush=True)
    report['after_resolved'] = wait_for_successes(1 if args.resolve_existing else 2)
    report['resolved_accepted_at'] = datetime.now(timezone.utc).isoformat()
    report['result'] = 'PASS'
    print('PASS: Slack accepted the RESOLVED notification.', flush=True)
except Exception as error:
    report['result'] = 'FAIL'
    report['error'] = str(error)
    raise
finally:
    report_path.write_text(json.dumps(report, indent=2)+'\n')
    if posted and not resolved:
        alert['endsAt'] = timestamp(datetime.now(timezone.utc))
        request('/api/v2/alerts', [alert])
