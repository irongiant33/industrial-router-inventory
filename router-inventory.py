import csv
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from getpass import getpass
from netmiko import ConnectHandler, NetmikoAuthenticationException, NetmikoTimeoutException

DEVICES_FILE = "router_hosts.txt"   # One IP or FQDN per line
OUT_DIR = "ir_inventory_out"
MAX_WORKERS = 10

BASE_COMMANDS = [
    "show inventory",
    "show platform",
    "show power",
    "show environment all",
    "show interfaces",
    "show running-config | section controller cellular",
    "show running-config | include dying-gasp",
    "show controllers ethernet-oam",
    "show app-hosting list",
    "show iox-service",
    "show logging | include CELLWAN|RSSI|RSRP|SINR|dying",
]

IR1835_EXTRA_COMMANDS = [
    "show platform hardware gps detail",
    "show platform hardware gps mode",
    "show platform hardware gps status",
    "show running-config | section controller gps-dr",
    "show diag all eeprom",
]


def load_hosts(path: str) -> list[str]:
    with open(path, "r", encoding="utf-8") as f:
        return [
            line.strip()
            for line in f
            if line.strip() and not line.strip().startswith("#")
        ]


def run_cmd(conn, cmd: str, read_timeout: int = 45) -> str:
    try:
        return conn.send_command(cmd, read_timeout=read_timeout)
    except Exception as cmd_err:
        return f"[COMMAND ERROR: {cmd_err}]"


def detect_platform(version_out: str) -> str:
    if re.search(r"\bIR1835\b", version_out, re.I):
        return "IR1835"
    if re.search(r"\bIR1101\b", version_out, re.I):
        return "IR1101"
    return "UNKNOWN"


def discover_cellular_slots(ip_int_br_out: str) -> list[str]:
    # Matches Cellular0/1/0, Cellular0/4/0, etc. (skips Cellular0/1/0.1 subinterfaces)
    raw = re.findall(r"\bCellular(\d+/\d+/\d+)(?!\.\d)", ip_int_br_out, re.I)
    # Deduplicate while preserving order
    return list(dict.fromkeys(raw))


def build_cellular_commands(slots: list[str]) -> list[str]:
    cmds = []
    for slot in slots:
        cmds.extend([
            f"show cellular {slot} hardware",
            f"show cellular {slot} security",
            f"show cellular {slot} network",
            f"show cellular {slot} radio",
            f"show cellular {slot} gps detail",
            f"show cellular {slot} all",
        ])
    return cmds


def collect_device(host: str, username: str, password: str, enable_secret: str) -> dict:
    device = {
        "device_type": "cisco_xe",
        "host": host,
        "username": username,
        "password": password,
        "secret": enable_secret,
        "fast_cli": False,
        "timeout": 30,
    }

    transcript = []
    status = "ok"
    error_msg = ""
    platform = ""
    cell_slots = []

    try:
        with ConnectHandler(**device) as conn:
            if enable_secret and not conn.check_enable_mode():
                conn.enable()

            run_cmd(conn, "terminal length 0")

            # Step 1: Discover platform & cellular slots
            ver_out = run_cmd(conn, "show version")
            transcript.append(f"=== show version ===\n{ver_out}\n")
            platform = detect_platform(ver_out)

            ip_int_out = run_cmd(conn, "show ip interface brief")
            transcript.append(f"=== show ip interface brief ===\n{ip_int_out}\n")
            cell_slots = discover_cellular_slots(ip_int_out)

            # Fallback if no Cellular interface is in ip int brief yet
            if not cell_slots:
                cell_slots = ["0/1/0"]

            # Step 2: Run base, platform-specific, and per-slot cellular commands
            cmds = list(BASE_COMMANDS)
            if platform == "IR1835":
                cmds.extend(IR1835_EXTRA_COMMANDS)
            cmds.extend(build_cellular_commands(cell_slots))

            for cmd in cmds:
                out = run_cmd(conn, cmd)
                transcript.append(f"=== {cmd} ===\n{out}\n")

    except (NetmikoTimeoutException, NetmikoAuthenticationException) as e:
        status = "auth_or_timeout"
        error_msg = str(e)
    except Exception as e:
        status = "error"
        error_msg = str(e)

    full_text = "\n".join(transcript)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", host)
    out_path = os.path.join(OUT_DIR, f"{safe_name}.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(
            f"Host: {host}\nPlatform: {platform}\nCellular Slots: {', '.join(cell_slots)}\n"
            f"Status: {status}\nError: {error_msg}\n\n"
        )
        f.write(full_text)

    # Best-effort quick extractions for triage (verify against raw .txt)
    ver_match = re.search(r"Cisco IOS XE Software,.*Version\s+([^\s,]+)", full_text)
    pwr_match = re.search(r"Total Power Consumed:\s*([0-9.]+\s*Watts?)", full_text, re.I)
    imeis = list(dict.fromkeys(re.findall(r"\bIMEI\s*[:=]\s*(\d{14,16})", full_text, re.I)))
    gps_modes = list(dict.fromkeys(re.findall(r"GPS Feature\s*=\s*(\w+)", full_text, re.I)))
    dying_gasp = "yes" if re.search(r"dying-gasp|dyinggasp", full_text, re.I) else "no/check"
    iox_running = ", ".join(
        dict.fromkeys(re.findall(r"^(\S+)\s+RUNNING\b", full_text, re.MULTILINE))
    )

    return {
        "host": host,
        "status": status,
        "platform": platform,
        "cellular_slots": ", ".join(cell_slots),
        "ios_xe_version": ver_match.group(1) if ver_match else "",
        "power_consumed": pwr_match.group(1) if pwr_match else "",
        "imeis": " | ".join(imeis),
        "gps_feature": " | ".join(gps_modes),
        "dying_gasp_ref": dying_gasp,
        "iox_running_apps": iox_running,
        "error": error_msg,
    }


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    hosts = load_hosts(DEVICES_FILE)
    if not hosts:
        raise SystemExit(f"No hosts found in {DEVICES_FILE}")

    username = input("SSH username: ").strip()
    password = getpass("SSH password: ")
    enable_secret = getpass("Enable secret (leave blank if not needed): ")

    rows = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(collect_device, h, username, password, enable_secret): h
            for h in hosts
        }
        for fut in as_completed(futures):
            res = fut.result()
            rows.append(res)
            print(f"[{res['status']}] {res['host']} ({res['platform']}) {res['error']}".strip())

    rows.sort(key=lambda r: (r["platform"], r["host"]))
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    csv_path = os.path.join(OUT_DIR, f"summary_{ts}.csv")
    fieldnames = [
        "host",
        "status",
        "platform",
        "cellular_slots",
        "ios_xe_version",
        "power_consumed",
        "imeis",
        "gps_feature",
        "dying_gasp_ref",
        "iox_running_apps",
        "error",
    ]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nSaved raw outputs to {OUT_DIR}/ and summary to {csv_path}")


if __name__ == "__main__":
    main()