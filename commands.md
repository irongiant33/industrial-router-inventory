# Cisco Catalyst IR1101 & IR1800 Read-Only Inventory Commands

Replace `<slot>` with the cellular slot/subslot discovered from `show ip interface brief` or `show platform` (commonly `0/1/0` or `0/2/0` on IR1101; varies by PIM/chassis layout on IR1835).

## 1. Platform, Version & Expansion Modules
- `show version`
- `show inventory`
- `show platform`

## 2. Power, Environment & Dying Gasp
- `show power`
- `show environment all`
- `show diag all eeprom` (IR1835 / FRU-capable trains)
- `show running-config | include dying-gasp`
- `show controllers ethernet-oam`

## 3. Ports & Relative Utilization
- `show ip interface brief`
- `show interfaces`
- `show interfaces summary`

## 4. Cellular Modems, SIMs & Signal Strength
- `show running-config | section controller cellular`
- `show cellular <slot> hardware`
- `show cellular <slot> security`
- `show cellular <slot> network`
- `show cellular <slot> radio`
- `show cellular <slot> all`
- `show logging | include CELLWAN|RSSI|RSRP|SINR|dying`

## 5. GPS / GNSS Status
- `show cellular <slot> gps detail`
- `show platform hardware gps detail` (IR1835)
- `show platform hardware gps mode` (IR1835)
- `show platform hardware gps status` (IR1835)
- `show running-config | section controller gps-dr` (IR1835)

## 6. IOx Applications
- `show app-hosting list`
- `show iox-service`