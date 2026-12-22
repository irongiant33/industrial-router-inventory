# Router Inventory

Read-only inventory collector for Cisco Catalyst IR1101 and IR1835 routers. It connects over SSH (Netmiko), runs a set of `show` commands on each device, saves the raw output, and writes a CSV summary.

## Files

| File | Purpose |
|------|---------|
| `router-inventory.py` | Main script |
| `router_hosts.txt` | Target routers, one IP or FQDN per line (`#` for comments) |
| `commands.md` | Reference list of the read-only commands, grouped by topic |
| `requirements.txt` | Python dependencies |
| `ir_inventory_out/` | Output directory (created automatically) |

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Usage

1. Add router addresses to `router_hosts.txt`.
2. Run:
   ```bash
   python router-inventory.py
   ```
3. Enter the SSH username, password, and enable secret (leave blank if not needed) when prompted.

Devices are polled in parallel (10 workers by default; see `MAX_WORKERS`).

## What it does

- Runs `show version` and `show ip interface brief` to detect the platform (IR1101, IR1835, or UNKNOWN) and discover cellular slots (falls back to `0/1/0`).
- Runs the base command set: inventory, platform, power, environment, interfaces, cellular config, dying-gasp, Ethernet OAM, IOx/app-hosting, and relevant logs.
- On IR1835, adds the GPS and EEPROM commands.
- Runs per-slot `show cellular <slot> ...` commands (hardware, security, network, radio, gps, all).

All commands are read-only.

## Output

In `ir_inventory_out/`:

- `<host>.txt`: full raw transcript for each device, with a header showing platform, slots, status, and any error.
- `summary_<UTC timestamp>.csv`: one row per device with host, status, platform, cellular slots, IOS XE version, power consumed, IMEIs, GPS feature, dying-gasp reference, running IOx apps, and error.

The CSV values are extracted by regex for quick triage. Verify against the raw `.txt` files before relying on them.

## Notes

- Credentials are prompted at runtime and never stored.
- Device type is `cisco_xe`; each command has a 45s read timeout.
- Raw output may contain sensitive data (IMEIs, config snippets), so treat `ir_inventory_out/` accordingly.
