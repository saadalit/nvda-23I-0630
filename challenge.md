# Engineering challenge

## Instructor follow-up

The instructor's feedback, as relayed in the project conversation, asked the
service to use the current and previous OHLCV bars, respect the supplied next
trading date, detect skew in volume, and automatically train and deploy a
passing model. Missing or corrupt values should be treated as data quality
failures while the current deployment stays active. The instructor also
clarified that the Market API URL is the only deployment input they will
supply.

This case study records the response to that feedback. No separate written
individual exercise was supplied in the repository.

## Diagnosis and changes

| Finding | Implemented response |
|---|---|
| The original startup required a token and a session ID. | Let the URL select replay, discover the session from the instructor API, and scope each prediction and receipt to the discovered session. Send a bearer header only if configured. |
| The original drift checks did not explicitly measure raw-volume skewness. | Track the adjusted skewness of the most recent 25 valid trading sessions against same-length historical fitting windows. Record the observed score and thresholds in operational evidence. |
| A data-quality event could occur while an earlier candidate was queued. | Archive the bad snapshot, send an `INVALID_DATA` abstention, and pause fitting or promotion while the snapshot is unresolved. Valid later input allows the existing job to continue. |
| The landing-page URL modal could be mistaken for the instructor's replay workflow. | Open the hosted URL directly on readiness. Put the optional POST test tool on a separate page. Configure the real Market API in `.env`. |

## Verification

```sh
docker compose exec -T app python -m pytest -q tests/test_replay.py tests/test_lifecycle_replay.py tests/test_policy.py
docker compose -f compose.yaml -f compose.mock.yaml up --build -d
python3 scripts/verify-local-replay.py
```

- The URL-only replay test starts with no token or session setting, ignores an
  invalid session response, discovers the real fixture ID, and recovers the
  exact POST and receipt after restart.
- The initial DVC snapshot registered skewness 1.77 and remained clear. With a
  controlled volume spike, the score rose to 5.00 and triggered drift.
- The controlled listener submits an abstention for a corrupt bar, preserves
  the incumbent, and later submits with the promoted candidate hash after a
  valid snapshot and successful gate.
- The evaluation URL opens directly to [service inspection](https://nvda-32-236-233-113.sslip.io/).

[Volume-skew measurements](evidence/volume-skew-check.json) ·
[URL-only Compose rehearsal](evidence/url-only-compose.json) ·
[Replay and promotion tests](tests/test_lifecycle_replay.py)

The checks used controlled replay. Acceptance and scoring on the instructor's
server can be verified when the instructor releases its URL and session.
