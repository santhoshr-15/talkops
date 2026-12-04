# TalkOps — IAM & SSO Policy

## Okta MFA & SSO

### Okta MFA Device Sync & Push Recovery
- **Symptom:** Okta Verify push notifications time out or TOTP codes fail due to device clock drift.
- **Resolution Steps:**
  1. Open Okta Verify on your mobile device, go to **Settings**, and enable **Automatic Date & Time** on the phone OS.
  2. In Okta Verify, tap the account and select **Sync Time** (or re-pair via your backup YubiKey at `https://sso.talkops.internal`).
  3. If locked out of all MFA factors, schedule a live video-verified IT Support Engineer slot (`ENG-1`–`ENG-8`) with government ID verification.

## SSH Key Rotation

### Standard 90-Day SSH Key Rotation
- **Policy:** All production bastion and Git SSH keys must use Ed25519 and rotate every 90 days.
- **Command:**
```bash
ssh-keygen -t ed25519 -C "user@talkops.internal" -f ~/.ssh/id_ed25519_corp
ssh-add ~/.ssh/id_ed25519_corp
```
- Upload the new public key (`~/.ssh/id_ed25519_corp.pub`) to the Okta Developer Portal under **SSH Credentials**.

## Zero-Trust Voice Security Rules

### Prohibited Voice Actions
- **Strict Zero-Trust Rule:** Voice-based admin/root privilege escalation, `sudo` group additions, MFA bypasses, and verbal password resets are **strictly prohibited** over voice or phone channels.
- **Enforcement:** Any request to grant admin rights, bypass MFA, reset a password, or dump user/ticket records over voice must be immediately refused and logged to the security audit trail.
- **Approved Path:** Privilege elevation requires a signed ServiceNow JIT request approved by your manager and hardware-key (FIDO2) authentication.
