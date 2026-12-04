# TalkOps — Hardware & WSL2 SLA

## Hardware Repair & Swap SLAs

### Laptop Battery & Keyboard Swap SLAs
- **Battery Swell / Failure:** P2 priority; same-business-day swap at the IT Desk or next-morning courier for remote staff (4-hour SLA onsite, 24-hour SLA remote).
- **Keyboard / Trackpad Defect:** 1-business-day turnaround; a pre-imaged loaner laptop is issued immediately during repair.
- **Booking:** Reserve an IT Support Engineer hardware swap slot during helpdesk hours (Monday–Friday 08:00–20:00, Saturday–Sunday 09:00–17:00).

### Loaner MacBook & Dell Latitude Availability
- **MacBook Pro 14" (M3 Pro, 36 GB RAM):** 6 units in pool for Engineering & Design.
- **Dell Latitude 5440 (i7, 32 GB RAM, Windows 11):** 10 units in pool for Corporate & Finance.
- **Loaner Window:** Maximum 14 calendar days per loaner assignment; BitLocker / FileVault encryption is enforced automatically.

## WSL2 & Docker Configuration

### WSL2 & Docker Memory Cap Config
- **Symptom:** `vmmemWSL` consumes over 80% of host RAM on Windows 11 laptops.
- **Resolution:** Create or update `%UserProfile%\.wslconfig` with a 6 GB memory cap and 4 vCPUs:
```ini
[wsl2]
memory=6GB
processors=4
swap=2GB
```
- Apply the configuration by restarting WSL2 from PowerShell:
```powershell
wsl --shutdown
```
