# PDU collector on galileo

**Purpose:** make the view-only PDU user, install the PDU collector on galileo, and check it.
**Status:** 2026-12-16. Not installed. Ravi runs every step. Each block names its host. Every command has its expected output in a comment. The API is in [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md).

The collector reads PDU outlets 1, 2, 3, 6 and 12 only. It can only read: a code allowlist, and a view-only account. Other teams' servers are on the same PDU, so do not give the account any other privilege.

## 0. Variables

Run this block first, in every new shell, on the KVM and on galileo. The values come from [lab-parameters.md](lab-parameters.md).

**KVM and galileo**

```bash
GALILEO=192.168.8.35; JOULE=192.168.206.82; KEPLER=192.168.206.238; PDU=192.168.10.72; GALILEO_CLUSTER=192.168.206.200   # lab addresses. Expected: no output
```

## 1. Files

| Item | Name in the repository | Name on galileo |
|---|---|---|
| Program | `pdu_collector/`, with `agent/__init__.py`, `agent/util.py`, `agent/store.py`, `agent/window.py`, `agent/api/__init__.py`, `agent/api/auth.py` | `/opt/ocloud-pdu/` |
| Outlet map | `pdu_collector/outlets.ini.example` | `/etc/ocloud-pdu/outlets.ini` |
| PDU user and password, mode 600 | not in the repository | `/etc/ocloud-pdu/pdu-credentials.ini` |
| Token of the agent, mode 600 | not in the repository | `/etc/ocloud-pdu/token` |
| systemd unit | `pdu_collector/ocloud-pdu-collector.service` | `/etc/systemd/system/ocloud-pdu-collector.service` |

The collector listens on port 5020, on 192.168.8.35 (KVM network) and 192.168.206.200 (cluster network, for Prometheus later). It does not listen on other interfaces of galileo, for example the controller network 10.10.10.1 or the PDU network.

## 2. View-only user on the PDU

Do this in the PDU web interface, as an administrator, with the rack owner's OK. The menu names are from the PX4 user guide 4.3.11 (assumed: the screen shows the exact names).

1. Open `https://192.168.10.72` in a browser on the KVM, and log in as an administrator.
2. Open User Management, then Roles. Make a role `testbed-view`.
3. Give the role only "Unrestricted View Privileges". Do not give "Switch Outlet" or any "Change" privilege.
4. Open the privilege list of `testbed-view`. Check that it holds one item: "Unrestricted View Privileges".
5. Open User Management, then Users. Make the user `ocloud-view` with a long random password.
6. Give the user only the role `testbed-view`. Remove any other role, for example "Operator". Leave SNMPv3 access off.
7. Log out. Log in as `ocloud-view` in a private browser window.
8. Open the outlet page. Check that the outlet power is visible. Check that the switch buttons are absent, or that a switch attempt is refused. Do not switch an outlet to test it.

## 3. Checks on galileo

**galileo**

```bash
ss -ltn '( sport = :5020 )'   # port check. Expected: only the header line State Recv-Q Send-Q Local Address:Port Peer Address:Port
ip -4 -br addr | grep -E '192\.168\.8\.35|192\.168\.206\.200'   # both listen addresses. Expected: two lines
python3 --version   # Expected: Python 3.9.25
timedatectl show -p NTPSynchronized   # Expected: NTPSynchronized=yes
```

## 4. Installation

Pack the committed code on the KVM, on `main` after the merge:

**KVM**

```bash
# run from: ~/ocloud-telemetry-agent
git status --short   # Expected: no output
git archive --format=tar.gz --add-virtual-file=pdu_collector/VERSION:$(git rev-parse --short HEAD) -o ~/ocloud-pdu.tgz HEAD pdu_collector agent/__init__.py agent/util.py agent/store.py agent/window.py agent/api/__init__.py agent/api/auth.py   # Expected: no output
tar -tzf ~/ocloud-pdu.tgz | wc -l   # Expected: 18
scp ~/ocloud-pdu.tgz root@"$GALILEO":/root/   # Expected: ocloud-pdu.tgz  100% ...
scp -p ~/.ocloud-agent-token root@"$GALILEO":/root/ocloud-pdu-token   # the agent token, mode 600 is kept. Expected: ocloud-pdu-token  100% ...
```

Install on galileo as root:

**galileo**

```bash
install -d -m 755 /opt/ocloud-pdu && tar -xzf /root/ocloud-pdu.tgz -C /opt/ocloud-pdu && cat /opt/ocloud-pdu/pdu_collector/VERSION   # Expected: the short commit of main
install -d -m 700 /etc/ocloud-pdu && install -m 600 /root/ocloud-pdu-token /etc/ocloud-pdu/token && rm /root/ocloud-pdu-token   # Expected: no output
install -m 644 /opt/ocloud-pdu/pdu_collector/outlets.ini.example /etc/ocloud-pdu/outlets.ini && grep -E '^(poll_s|allowed_outlets|listen|port) ' /etc/ocloud-pdu/outlets.ini   # Expected: allowed_outlets = 1,2,3,6,12, poll_s = 5, listen = 192.168.8.35,192.168.206.200, port = 5020
install -m 600 /dev/null /etc/ocloud-pdu/pdu-credentials.ini   # empty file, mode 600. Expected: no output
read -r -p 'PDU user: ' U; read -rs -p 'PDU password: ' P; echo; printf '[pdu]\nuser = %s\npassword = %s\n' "$U" "$P" > /etc/ocloud-pdu/pdu-credentials.ini; unset U P   # type ocloud-view and its password. Expected: no output
stat -c '%a %n' /etc/ocloud-pdu/pdu-credentials.ini /etc/ocloud-pdu/token   # Expected: 600 for both
```

Pin the certificate of the PDU. The PDU keeps its certificate (no change on the PDU). The collector stores its SHA-256 fingerprint and refuses any other certificate before it sends anything (TD80). Read the fingerprint once:

**galileo**

```bash
openssl s_client -connect "$PDU":443 </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256   # read-only TLS handshake. Expected: sha256 Fingerprint=XX:XX:... (32 pairs)
```

Compare it with the fingerprint in the PDU web interface (Device Settings, then Security, then SSL Certificate). They must be equal: this check proves that galileo spoke to the PDU itself. Then write it into the outlet map:

**galileo**

```bash
FP=$(openssl s_client -connect "$PDU":443 </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256 | cut -d= -f2); echo "$FP"   # Expected: the same 32 pairs as above
sed -i "s/^pin_sha256 =.*/pin_sha256 = ${FP:?no fingerprint read}/" /etc/ocloud-pdu/outlets.ini && grep '^pin_sha256' /etc/ocloud-pdu/outlets.ini   # Expected: pin_sha256 = XX:XX:... (the fingerprint)
```

The fingerprint is not a secret. If the PDU gets a new certificate, the collector stops with `does not match pin_sha256`. Then read and compare the new fingerprint as above, and restart the service.

Start the service:

**galileo**

```bash
install -m 644 /opt/ocloud-pdu/pdu_collector/ocloud-pdu-collector.service /etc/systemd/system/ && systemctl daemon-reload   # Expected: no output
systemctl start ocloud-pdu-collector && sleep 5 && systemctl is-active ocloud-pdu-collector   # Expected: active
journalctl -u ocloud-pdu-collector -n 5 --no-pager   # Expected: ... outlets 1,2,3,6,12, poll every 5 s, serving on 192.168.8.35,192.168.206.200 port 5020
systemctl enable ocloud-pdu-collector   # start after a reboot. Expected: Created symlink ...
```

## 5. First checks

From the KVM, with kepler at idle (no gNB):

**KVM**

```bash
curl -s -m 5 http://"$GALILEO":5020/healthz   # open route. Expected: {"ok": true, "ts": ..., "version": "COMMIT", "poll_s": 5.0, "newest_sample_age_s": 0 to 5}
curl -s -m 5 -o /dev/null -w '%{http_code}\n' http://"$GALILEO":5020/metrics   # without the token. Expected: 401
T=$(date +%s); curl -s -m 20 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" "http://$GALILEO:5020/window?from=$((T-70))&to=$((T-10))" | python3 -c 'import json,sys; d=json.load(sys.stdin); print([(s["server"], s["mean_w"], s["coverage"], s["reason"]) for s in d["servers"]]); print([(r["ru"], r["mean_w"]) for r in d["rus"]])'   # Expected: kepler near 238 W, coverage 1.0, reason None; joule None with "server power not metered yet"; RU-A near 33 W, RU-B near 29 W
```

After 24 h, check the integration against the PDU Wh counter:

**KVM**

```bash
curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://"$GALILEO":5020/metrics | grep meter_energy_ratio   # Expected: each value from 0.99 to 1.01
```

After the first hour, open the PDU event log in the web interface (Maintenance, then View Event Log). Check two things:

1. `ocloud-view` logged in once for each start of the collector, not for each poll.
2. The log has no outlet switch and no change of a setting by `ocloud-view`.

## 6. Poll every second

After one week at 5 s, and when the event log is clean (TD69):

**galileo**

```bash
sed -i 's/^poll_s = 5$/poll_s = 1/' /etc/ocloud-pdu/outlets.ini && grep '^poll_s' /etc/ocloud-pdu/outlets.ini   # Expected: poll_s = 1
systemctl restart ocloud-pdu-collector && sleep 5 && journalctl -u ocloud-pdu-collector -n 1 --no-pager   # Expected: ... poll every 1 s ...
```

## 7. joule after the cord move

After Ravi moves the active power supply of joule to outlet 3 (TD68):

**galileo**

```bash
sed -i '/^\[server.joule\]/,/^\[/ s/^state = not_connected$/state = connected/' /etc/ocloud-pdu/outlets.ini && grep -A2 '^\[server.joule\]' /etc/ocloud-pdu/outlets.ini   # Expected: outlets = 3,12 and state = connected
systemctl restart ocloud-pdu-collector   # Expected: no output
```

Then repeat the window check of section 5. joule must show a value above 50 W and `reason` None.

## 8. Troubleshooting

| Log line | Cause and action |
|---|---|
| `cannot start: ... has mode 644; it must be 600` | Run `chmod 600` on the file that the line names |
| `cannot start: outlet N ... is not in allowed_outlets` | The outlet map names an outlet of another team. Correct the map. |
| `cannot start: outlet N has the label ...` | The PDU numbers its outlets in another way. Stop. Report it before any change. |
| `cannot start: ... HTTP 401` | Wrong user or password, or the role is missing |
| `cannot start: [pdu] pin_sha256 must be the SHA-256 fingerprint ...` | The pin is empty or not 64 hex digits. Do the pin step of section 4. |
| `... the PDU certificate (SHA-256 ...) does not match pin_sha256; nothing was sent` | The PDU shows another certificate. Compare the new fingerprint with the PDU web interface before you change the pin. |
| `poll failed (N in a row)` | The PDU did not answer. After 3 errors the collector polls every 5 s, after 6 every 30 s. |

To stop the collector: `systemctl stop ocloud-pdu-collector`. Nothing on the PDU changes. The view-only user stays until Ravi decides to remove it.

## 9. References

- [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md), [lab-parameters.md](lab-parameters.md), [design.md](../1-overview/design.md) TD68, TD69 and TD75 to TD80.
- Raritan PX4 user guide 4.3.11: https://cdn1.raritan.com/download/pdu-g4/4.3.11/PDU_G4_UG_H1_4.3.11.pdf
- Code: `pdu_collector/`, `tests/test_pdu_collector.py`.
