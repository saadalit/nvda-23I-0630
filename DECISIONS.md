# Engineering decisions

## Data and modeling

The local file contains multiple tickers. Filter NVDA with `Name` before applying the six-field contract. Preserve original bytes and use the supplied adjustment basis. XNYS sessions identify actual gaps without treating weekends or holidays as missing. The next session label cannot cross a missing bar. The production target date always comes from the instructor response.

Use five features derived from completed bars and compare regularized logistic regression with a small histogram gradient boosting model. Choose using expanding chronological folds, dropping boundary labels whose observation crosses the split. Keep a final 20% holdout for reporting. For the full snapshot the tree won cross-validation by a narrow margin (Brier 0.24772 versus 0.24796). On the untouched 250-row holdout, it scored Brier 0.25996 versus 0.25078 for the causal baseline, accuracy 0.508, balanced accuracy 0.47950 and coverage 1.0. The initial snapshot independently selected logistic regression and scored Brier 0.24691 versus 0.24684. The model emits a probability with modest historical support and no implied trading return.

## Adaptation and serving

Compare the last 25 complete vectors with up to 250 stored training observations using KS tests on single-day returns, trailing volatility and relative log volume. Actionable input drift requires KS â‰¥ 0.40 and p â‰¤ 0.01 for any monitored feature. This combination requires a sizable empirical distribution shift while filtering small-sample noise. Monitor up to 30 matured outcomes for the current model, with a minimum of 12. Flag absolute mean probability error â‰¥ 0.20 or Brier degradation â‰¥ 0.08 relative to its validation score. These are operational heuristics with correlated inputs and small samples, so the quality gate makes the deployment decision.

Deduplicate episodes, and retain blocked jobs until new authoritative history arrives. Candidate and incumbent are evaluated on the same 12 completed labeled examples strictly after the incumbent's fitting cutoff. Require both classes in the validation and training sets, at least 80 past-only fitting rows, verified serialization, and an absolute Brier improvement of at least 0.002. Fit on up to 160 recent training rows to adapt to changing conditions. A short replay can detect a shift and record blocked training before enough new labels are observable. MLflow tracks rejected as well as promoted artifacts. An atomic serving pointer with a previous artifact supports recovery without overwriting the incumbent.

The real historical audit showed 68 flagged windows among 257 consecutive observations. It rejected the first candidate because its Brier loss grew from 0.2660 to 0.2682. Consecutive windows overlap and no ground-truth drift labels exist, so this count is neither an independent test nor a false-positive rate. The end-to-end controlled scenario covers the complementary case where the gate passes. A promotion in flight is persisted before switching the serving pointer, so recovery can finish reporting a serving change after interruption.

## Operations, risks and verification

Use a policy agent with explicit tool actions instead of an external LLM dependency. A single poller persists exact wire payloads and receipts in SQLite. Prediction traffic has separate execution from evidence and candidate training. Keep the raw snapshot, immutable payload, and serialized model digest for audit. Pending acknowledgements recover via an identical retry. Invalid snapshots produce explicit abstentions and can be repaired by later authoritative windows.

The owner approved sharing both normalized NVDA snapshots with collaborators in the private repository. A DVC file remote backed by two small Git objects gives collaborators reproducible pulls with ordinary repository access. The original multi-stock CSV, raw replay observations, model binaries, and runtime credentials remain outside Git. The application image excludes all data objects.

GitHub Actions validates the same app image it publishes. Local Compose is the deployment and uses a distinct project and host monitoring ports to coexist with the preparation environment. The readiness gate includes artifact verification. Live coverage and probability skill remain unknown until instructor replay.

After FINISHED, only previously attempted prediction payloads are eligible for receipt recovery. Use the announced evidence cutoff as the local recovery bound because the specification gives no separate recovery duration. If no cutoff is announced, use ten minutes from observed FINISHED. Record unresolved IDs at expiry.

## Follow-up evaluation protocol

Use only the 1,000-row DVC snapshot for the follow-up model comparison. The
later published 250-row holdout has already been reported and is excluded.
Fit the existing models on expanding prefixes ending before the next fold's
first feature date, and evaluate three disjoint chronological validation folds
covering 50–65%, 65–80%, and 80–100% of eligible development rows. Compare
against the prior 60 known labels clipped to [0.05, 0.95]. Report per-fold
coverage, class balance, calibration bins and paired Brier differences.

For the promotion study, use fixed 12-label evaluation windows at a 25-session
stride. Train both versions on disjoint prior data, use the existing
80–160-row candidate limits and 0.002 Brier gate, and compare continuing
performance over the next 12 labels. The reference incumbent is deliberately
fixed throughout this sensitivity study. Separately count distinct KS episodes
on real development data and measure detection delay on a deterministic
volatility shock.

The development study favored logistic Brier loss over the tree in all three
folds and over the baseline in two. Both candidates that passed the 12-label
gate subsequently scored worse than the fixed incumbent on the next 12 labels.
The study flagged 346 overlapping windows across 13 distinct episodes and the
deterministic volatility shock was detected after nine sessions. These exploratory
results motivate a larger or repeated gate assessment before any future policy
change. The original 250-row holdout result and grading artifact are retained.
The study records all 19 candidate decisions, including 17 failures to pass.
See [the tracked study export](evidence/model-sensitivity.json).


## Instructor feedback on volume skew and bad data

While replay runs, GET /v1/session supplies the phase, deadline and next
exchange session. GET /v1/bars supplies current and preceding completed
OHLCV bars. /market/status exposes that inspection state and shows whether
adaptation is paused. Dates come from the server. A future volume or close
is never present at prediction time.

For each valid replay snapshot, compare adjusted Fisher?Pearson skewness of
the most recent 25 raw volume observations with same-length windows from up
to 250 volumes used in fitting. Make the check only with at least 100
reference observations. A new episode requires the observed score to leave
the reference's 5th?95th percentile band and differ from its median by at
least 1.0. Overlapping windows make this an empirical alarm, not a
significance test. Constant windows use zero as the shape signal. Older
artifacts reconstruct the reference only through the original fitting
cutoff and report that source in the trace. The other drift and performance
tests still run independently.

A new trigger queues an automatic MLflow candidate. Training requires at
least five matured fitting rows from the trigger session onward, in addition
to the existing 80 training examples and twelve later validation examples.
Candidate and incumbent are compared on the same held-out rows. Promotion
requires improved Brier loss by at least 0.002. An invalid or pending
snapshot pauses new training and promotion while preserving the incumbent.
Missing values and interior exchange-session gaps trigger INVALID_DATA
abstention, archive the received snapshot, and leave drift unassessed.
