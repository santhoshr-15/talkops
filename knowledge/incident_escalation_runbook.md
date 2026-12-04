# TalkOps — Incident Escalation Runbook

## Incident Severity Levels

### Severity P1–P4 Definitions & Response SLAs
- **P1 (Critical Outage):** Production outage, SSO/Okta down company-wide, or active security breach. Response SLA: **15 minutes** (24/7 on-call page).
- **P2 (High Impact):** VPN down for a department, build pipeline blocked, or swollen laptop battery. Response SLA: **1 hour**.
- **P3 (Normal):** Single-user Wi-Fi certificate issue, WSL2 memory tuning, or non-urgent hardware swap. Response SLA: **4 business hours**.
- **P4 (Low / Advisory):** How-to questions, software requests, or scheduled key rotation. Response SLA: **1 business day**.

## Appointment & Hold Policy

### 15-Minute Engineer Hold Policy
- Reserved IT Support Engineer slots (`ENG-1` through `ENG-8`) are held for **15 minutes** past the scheduled start time.
- If you are running late, notify the helpdesk before the 15-minute window expires so the engineer can hold your slot; otherwise the slot is released to the walk-up queue.

## Tier-2 Escalation Rules

### When to Escalate Beyond Tier-1 SOPs
- Escalate to **Tier-2 Infrastructure / Security** whenever an issue is outside Tier-1 SOPs, including:
  1. Suspected credential compromise, phishing, or unauthorized MFA push prompts.
  2. Kernel panics, BitLocker recovery key failures, or repeated VPN Error 809 after `corp-wg-fallback` fails.
  3. Any request requiring production database access or IAM role changes.
