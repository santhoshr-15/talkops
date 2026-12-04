# TalkOps — VPN & Network SOP

## WireGuard Corporate VPN

### Error 809 & Tunnel Timeout Fixes
- **Symptom:** WireGuard client hangs on handshake or returns Error 809 after sleep/wake or hotel/public Wi-Fi transitions.
- **Resolution Steps:**
  1. Toggle the corporate tunnel off and wait 5 seconds before reconnecting.
  2. Check UDP port 51820 reachability; if blocked on a captive portal, switch to the TCP-443 fallback profile (`corp-wg-fallback`).
  3. Restart the WireGuard tunnel service from an elevated terminal:
```powershell
Restart-Service WireGuardTunnel$corp-vpn
```
  4. On macOS, bounce the interface using:
```bash
sudo wg-quick down corp-vpn && sudo wg-quick up corp-vpn
```

## DNS & Wi-Fi Troubleshooting

### DNS Flush Commands
- **Symptom:** Internal hostnames (`*.internal.talkops.local`) fail to resolve after connecting to WireGuard.
- **Windows:**
```powershell
ipconfig /flushdns
Clear-DnsClientCache
```
- **macOS:**
```bash
sudo dscacheutil -flushcache && sudo killall -HUP mDNSResponder
```

### Corporate Wi-Fi Certificate Renewal
- **Symptom:** `Corp-Secure-8021X` prompts for credentials or rejects connection due to an expired SCEP device certificate.
- **Resolution Steps:**
  1. Connect temporarily to `Corp-Guest` or wired Ethernet.
  2. Trigger MDM certificate renewal via Company Portal / Jamf Self Service:
```powershell
certutil -pulse
```
  3. Rejoin `Corp-Secure-8021X` and verify the client certificate validity date is greater than 30 days.
