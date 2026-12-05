# Assessment and collaborator audit

The source is the instructor's local `instructions/README.md`, the checked-in implementation plan and the follow-up verification results. Compose is the primary deployment. Airflow and Kubernetes are supplemental.

| Requirement | Evidence |
|---|---|
| Reproducible access | A clean clone with no DVC cache pulled both normalized snapshots and matched both file digests. Private collaborators use the same Git access for DVC. CI repeats the pull and cold-start training. |
| Initial model and MLflow | Two real historical snapshot runs were recorded. The full-data tree's held-out Brier loss was 0.2600 compared with the 0.2508 causal baseline. The Airflow audit independently matched the serving version to a finished MLflow run with data revision and cutoff. |
| Drift and automatic adaptation | The exact production distribution test flagged 68 of 257 historical monitoring windows. Historical regimes do not supply drift labels, so the flagged count is an alert frequency. In the local protocol replay, the first actionable signal triggered real MLflow training and a justified rejection. Its candidate Brier loss was 0.2682 versus 0.2660 for the incumbent on the same 12 matured labels. The separate controlled test verified deferred training, actual promotion and the next submitted forecast's new artifact hash. |
| Replay and evidence | Earlier Compose verification recorded an accepted forecast, explicit invalid-data abstention, delayed settlement and receipt recovery after restart. The lifecycle test exercised promotion evidence bound to the original triggering event. Only the instructor can start the graded live replay. |
| Prometheus and Grafana | The actual NVDA target was UP. All eight provisioned Grafana queries ran against Prometheus and returned series, including one accepted forecast and one abstention. |
| Alertmanager and Slack | A real application metric triggered a labeled firing and resolved notification. Both Alertmanager Slack requests completed with zero failures. |
| Airflow | The optional three-task `nvda_release_audit` DAG succeeded against both DVC snapshots, live endpoints and MLflow. The internal replay worker owns adaptation. Airflow is optional in the assignment. |
| Kubernetes bonus | The `nvda-inspection` Deployment rolled out the real application with readiness and liveness probes and scaled from one to two replicas. Both were Ready, returned the same serving version, and appeared as endpoints in the ClusterIP Service. Inspection replicas run offline. |

Use the [evidence index](../evidence/README.md) for archived verification data. Instructor-issued access, the live replay and the individualized exercise remain external inputs.
