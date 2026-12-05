"""Frozen drift thresholds and asynchronous, quality-gated retraining."""

import logging
from threading import Lock

import numpy as np
from scipy.stats import ks_2samp, skew

from src.data import canonical_hash
from src.model import FEATURES, features, fit, labeled, metrics, probabilities

LOG = logging.getLogger(__name__)
RECENT = 25
SHIFT = .40
SHIFT_P = .01
PERFORMANCE_MIN = 12
PERFORMANCE_WINDOW = 30
BIAS = .20
BRIER_DEGRADATION = .08
TRAIN_MIN = 80
TRAIN_WINDOW = 160
VALIDATION_MIN = 12
IMPROVEMENT = .002
SKEW_MIN_REFERENCE = 100
SKEW_MIN_DELTA = 1.0
SKEW_TAILS = (.05, .95)
POST_TRIGGER_FIT_MIN = 5
DRIFT_FEATURES = ("return1", "volatility", "relative_volume")


def distribution_check(frame, reference):
    recent = frame.dropna(subset=list(FEATURES)).tail(RECENT)
    shifts = {}
    for feature in DRIFT_FEATURES:
        if len(recent) >= RECENT and len(reference.get(feature, [])) >= 100:
            result = ks_2samp(reference[feature], recent[feature])
            shifts[feature] = {"statistic": float(result.statistic), "p_value": float(result.pvalue)}
    detected = any(row["statistic"] >= SHIFT and row["p_value"] <= SHIFT_P for row in shifts.values())
    return detected, shifts


def volume_skew_check(frame, reference, trained_through):
    recent = frame["volume"].tail(RECENT).to_numpy(dtype=float)
    reference_volume = reference.get("volume", [])
    source = "model_manifest"
    if not reference_volume and trained_through:
        # Old artifacts lack raw volumes. Restrict reconstruction to known fitting dates.
        eligible = labeled(frame)
        reference_volume = eligible.loc[eligible.label_date <= trained_through, "volume"].tail(250).tolist()
        source = "historical_cutoff"
    if len(recent) < RECENT or not np.isfinite(recent).all() or len(reference_volume) < SKEW_MIN_REFERENCE:
        return {}
    windows = np.lib.stride_tricks.sliding_window_view(np.asarray(reference_volume, dtype=float), RECENT)
    varying = np.ptp(windows, axis=-1) > 0
    scores = np.zeros(len(windows))
    if varying.any():
        scores[varying] = skew(windows[varying], axis=-1, bias=False)
    current = float(skew(recent, bias=False)) if np.ptp(recent) > 0 else 0.0
    low, high = np.quantile(scores, SKEW_TAILS)
    median = float(np.median(scores))
    delta = current - median
    return {"observed": current, "reference_median": median, "reference_low": float(low),
            "reference_high": float(high), "delta": delta, "minimum_delta": SKEW_MIN_DELTA,
            "reference_quantiles": list(SKEW_TAILS), "window_sessions": RECENT,
            "reference_rows": len(reference_volume), "reference_source": source,
            "detected": bool((current < low or current > high) and abs(delta) >= SKEW_MIN_DELTA)}


class Policy:
    def __init__(self, store, registry, tracking):
        self.store, self.registry, self.tracking = store, registry, tracking
        self.lock = Lock()

    def trace(self, event, action, outcome, model=None, **details):
        self.store.put("last_action", action)
        return self.store.event(event, action, outcome, model, details)

    def observe(self, event_id, bars, frame, manifest):
        version = manifest.get("model_version")
        reference = manifest.get("drift_reference", {})
        distribution_shift, shifts = distribution_check(frame, reference)
        skewness = volume_skew_check(frame, reference, manifest.get("trained_through"))
        skew_shift = skewness.get("detected", False)
        records = sorted(self.store.get("matured", {}).values(), key=lambda row: row["target_date"])
        errors = [row["probability"] - row["truth"] for row in records if row["model_version"] == version][-PERFORMANCE_WINDOW:]
        performance = {}
        if len(errors) >= PERFORMANCE_MIN:
            performance = {"mean_error": float(np.mean(errors)), "brier": float(np.mean(np.square(errors)))}
        baseline = manifest.get("validation_metrics", {}).get("validation", {}).get("brier")
        degradation = bool(performance and (abs(performance["mean_error"]) >= BIAS or
                           (baseline is not None and performance["brier"] >= baseline + BRIER_DEGRADATION)))
        detected = distribution_shift or skew_shift or degradation
        with self.lock, self.store.transaction() as db:
            flags = self.store.get("drift_episode", {}, db=db)
            distribution = distribution_shift if shifts else flags.get("distribution", False)
            skew_flag = skew_shift if skewness else flags.get("volume_skew", False)
            performance_flag = degradation if performance else flags.get("performance", False)
            jobs = self.store.get("training_jobs", [], db=db)
            new = ((distribution_shift and not flags.get("distribution")) or
                   (skew_shift and not flags.get("volume_skew")) or
                   (degradation and not flags.get("performance")))
            actionable = new and not any(job["event_id"] == event_id for job in jobs)
            outcome = "DETECTED" if detected else ("CLEAR" if shifts or skewness or performance else "UNASSESSABLE")
            details = dict(actionable=actionable, shifts=shifts, volume_skew=skewness, window=RECENT, statistic_threshold=SHIFT,
                           p_threshold=SHIFT_P, matured_n=len(errors), matured_min=PERFORMANCE_MIN,
                           matured_window=PERFORMANCE_WINDOW, performance=performance, bias_threshold=BIAS,
                           brier_delta=BRIER_DEGRADATION, reference_brier=baseline)
            self.store.put("last_action", "DRIFT_CHECK", db=db)
            trigger = self.store.event(event_id, "DRIFT_CHECK", outcome, version, details, db=db)
            if actionable:
                jobs.append({"event_id": event_id, "trigger_evidence_id": trigger, "trigger_as_of": bars[-1]["date"],
                             "state": "PENDING"})
                self.store.event(event_id, "RETRAIN_REQUESTED", "QUEUED", version,
                                 {"trigger_evidence_id": trigger, "data_version": canonical_hash(bars),
                                  "label_cutoff": bars[-1]["date"]}, db=db)
                self.store.put("last_action", "RETRAIN_REQUESTED", db=db)
                self.store.put("training_jobs", jobs, db=db)
            self.store.put("drift_episode", {"distribution": distribution, "volume_skew": skew_flag,
                                            "performance": performance_flag}, db=db)
        return detected

    def run(self, stop):
        while not stop.is_set():
            try:
                self.work_once()
            except Exception:
                LOG.exception("Retraining worker could not process its queue")
            stop.wait(.4)

    def snapshot_allows_adaptation(self):
        inspection = self.store.get("market_snapshot")
        return inspection is None or inspection["quality"] == "VALID"

    def work_once(self):
        with self.lock:
            if not self.snapshot_allows_adaptation():
                return
            bars = self.store.get("history", [])
            jobs = self.store.get("training_jobs", [])
            job = next((row for row in jobs if row["state"] == "PROMOTING"), None)
        if job is not None:
            self.finish_promotion(job)
            return
        incumbent, serving = self.registry.serving()
        if not bars or incumbent is None:
            return
        version = incumbent["model_version"]
        head = (bars[-1]["date"], canonical_hash(bars), version)
        job = next((row for row in jobs if row["state"] in ("PENDING", "BLOCKED")
                    and row.get("examined") != list(head)), None)
        if job is None:
            return
        expected = {"trigger_evidence_id": job["trigger_evidence_id"], "data_version": head[1], "label_cutoff": head[0]}
        event = job["event_id"]
        promotion = None
        try:
            data = labeled(features(bars))
            fresh = data[data.index > incumbent["trained_through"]]
            trigger_as_of = job.get("trigger_as_of")
            if trigger_as_of:
                fresh = fresh[fresh.index >= trigger_as_of]
            validation = fresh.tail(VALIDATION_MIN)
            start = validation.index[0] if len(validation) else ""
            train = data[data.label_date < start].tail(TRAIN_WINDOW)
            new_fit_rows = int((train.index >= trigger_as_of).sum()) if trigger_as_of else None
            if (len(validation) < VALIDATION_MIN or validation.label.nunique() < 2 or
                    len(train) < TRAIN_MIN or train.label.nunique() < 2 or
                    (new_fit_rows is not None and new_fit_rows < POST_TRIGGER_FIT_MIN)):
                if job["state"] != "BLOCKED":
                    self.trace(event, "TRAIN", "BLOCKED", version, **expected, validation_rows=len(validation),
                               training_rows=len(train), required_validation=VALIDATION_MIN, required_training=TRAIN_MIN,
                               post_trigger_fit_rows=new_fit_rows, required_post_trigger_fit=POST_TRIGGER_FIT_MIN)
                self.complete(job, "BLOCKED", list(head))
                return
            self.trace(event, "TRAIN", "STARTED", version, **expected, fit_through=train.label_date.max(),
                       post_trigger_fit_rows=new_fit_rows)
            family = incumbent["family"]
            candidate = fit(family, train)
            candidate_p = probabilities(candidate, validation)
            current_p = probabilities(serving, validation)
            candidate_metrics = metrics(validation.label, candidate_p)
            incumbent_metrics = metrics(validation.label, current_p)
            result = {"validation": candidate_metrics, "incumbent": incumbent_metrics,
                      "validation_start": start, "validation_end": validation.index[-1]}
            manifest = self.registry.register(candidate, family, train, result, bars, self.tracking, f"replay:{head[1]}")
            passed = (np.isfinite(candidate_p).all() and candidate_metrics["brier"] + IMPROVEMENT <= incumbent_metrics["brier"])
            self.trace(event, "TRAIN", "COMPLETED", manifest["model_version"], **expected,
                       fit_through=manifest["trained_through"], mlflow_run_id=manifest["mlflow_run_id"])
            self.trace(event, "QUALITY_CHECK", "PASS" if passed else "FAIL", manifest["model_version"],
                       **result, minimum_brier_improvement=IMPROVEMENT, validation_minimum=VALIDATION_MIN,
                       incumbent_version=version, trigger_evidence_id=job["trigger_evidence_id"])
            if passed:
                pending = {"candidate": manifest, "incumbent_version": version,
                           "incumbent_sha256": incumbent["model_sha256"]}
                self.complete(job, "PROMOTING", list(head), **pending)
                promotion = job | pending | {"examined": list(head)}
            else:
                self.trace(event, "REJECT", "REJECTED", manifest["model_version"], incumbent_version=version,
                           trigger_evidence_id=job["trigger_evidence_id"], artifact=manifest["model_path"])
                self.complete(job, "REJECTED", list(head))
        except Exception as error:
            self.trace(event, "TRAIN", "FAILED", version, **expected, error=type(error).__name__)
            self.complete(job, "FAILED", list(head))
        if promotion:
            self.finish_promotion(promotion)

    def finish_promotion(self, job):
        manifest = job["candidate"]
        trigger = job["trigger_evidence_id"]
        try:
            with self.lock:
                if not self.snapshot_allows_adaptation():
                    return
                self.registry.promote(manifest)
                actual, _ = self.registry.serving()
                if actual is None or actual["model_sha256"] != manifest["model_sha256"]:
                    raise ValueError("verified candidate is not serving")
        except (OSError, ValueError) as error:
            self.trace(job["event_id"], "TRAIN", "FAILED", job["incumbent_version"],
                       error=type(error).__name__, trigger_evidence_id=trigger,
                       data_version=manifest["data_sha256"], label_cutoff=manifest["trained_through"])
            self.complete(job, "FAILED", job["examined"])
            return
        if not self.store.has_promotion(trigger):
            self.trace(job["event_id"], "PROMOTE", "SERVING", actual["model_version"],
                       old_model_version=job["incumbent_version"], old_model_sha256=job["incumbent_sha256"],
                       new_model_version=actual["model_version"], new_model_sha256=actual["model_sha256"],
                       serving_model_version=actual["model_version"], artifact=actual["model_path"],
                       trigger_evidence_id=trigger)
        self.complete(job, "PROMOTED", job["examined"])

    def complete(self, job, state, head, **fields):
        with self.lock:
            jobs = self.store.get("training_jobs", [])
            for current in jobs:
                if current["trigger_evidence_id"] == job["trigger_evidence_id"]:
                    current.update(state=state, examined=head, **fields)
                    break
            self.store.put("training_jobs", jobs)
