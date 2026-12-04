# Actions requiring you

## 1. AWS Agent Toolkit and project login

Profile: **mlops-activity**. Selected Region: **ap-southeast-2**. Confirm it in AWS Settings > View all projects > Overview > Additional Info > Region.

**Completed:** Windows and WSL AWS CLI installed; Windows browser login verified; WSL reuses that login with a credential process. Agent Toolkit installed 27 skills, its catalog returned 136 entries, and Codex's AWS MCP connection uses the named profile. The project rules include the new AWS experience guidance and your HIGH guidance preference.

**Remaining:** restart Codex to load the MCP connection and skills. Optionally run `/hooks` to inspect and trust the installed automatic-update hook; it stays inactive until trusted. Credentials last 12 hours and can be renewed for 90 days without another browser sign-in, according to the setup guide. If sign-in is needed again, run `aws login --profile mlops-activity --region ap-southeast-2` in Windows. Never send credentials in chat.

To use another AWS project later, log in under another named profile, add its name to the space-separated `AWS_MCP_PROXY_PROFILES` setting in Codex's MCP configuration, and restart Codex.

Check project billing/credit balance and plan in AWS Settings. The user requires **zero out-of-pocket spending**. No deployment is authorized during this setup. Keep Terraform's credit flag false. Any future cloud deployment needs an explicit request and confirmation that the project plan covers all associated costs without payment. No AWS resources are launched as part of local setup.

## 2. Slack workspace and webhook

**Completed December 4:** webhook configured and Alertmanager delivery verified for both FIRING and RESOLVED notifications. Two Slack requests completed with zero failures. The instructions below are retained for recreating the integration.

1. Create a workspace or obtain app-install permission.
2. Create `#mlops-alerts`.
3. At https://api.slack.com/apps create an app, enable Incoming Webhooks, and authorize that channel.
4. In PowerShell in the project directory, run `powershell -ExecutionPolicy Bypass -File .\Set-SlackWebhook.ps1` and paste the URL at the hidden-input prompt. It saves the ignored file, syncs the runtime and enables Alertmanager's Slack receiver.
5. Normal startup now preserves Slack automatically. If saving the URL manually instead, put only the URL in `secrets/slack_webhook`, sync the runtime, then run `bash scripts/activity.sh slack-up`.
6. Request a labeled delivery test. No external notifications are sent automatically during preparation.

## 3. GitHub

GitHub authentication is complete in WSL. The preparation repository is private: https://github.com/saadalit/mlops-activity-prep. All workflows are manual to avoid automatic CI usage; verify that your included Actions allowance covers the run before starting Validate preparation. Local configuration and rule checks have passed.

The Publish workflow is manual and requires the actual application Dockerfile. A private GHCR image requires a package-read credential on EC2. The manual Deploy workflow needs environment `activity-aws` secrets `EC2_HOST`, `EC2_SSH_KEY`, and verified `EC2_KNOWN_HOSTS`. It cannot be exercised until the actual application and AWS deployment exist. GitHub-hosted runner IPs change; the restrictive SSH security group will block them unless a controlled deployment access method is configured. Use local SSH deployment for the activity by default; do not open SSH worldwide to make CI work.

## 4. Tomorrow's specification

Supply the current records endpoint, schema, target, drift definitions, accuracy measurement rules, and deployment requirements. The old PDF endpoint was not contacted. Infrastructure checks cannot establish final model accuracy or automatic retraining correctness.
