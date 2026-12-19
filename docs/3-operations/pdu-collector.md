# PDU collector on galileo

**Purpose:** make the view-only PDU user, install the PDU collector on galileo, and check it.
**Status:** 2026-12-19. Installed and running on galileo since 2026-12-16 06:46:52 UTC (Ravi), version `8a5a19a` since 2026-12-18, poll 5 s. The checks of the first day passed (section 5.1). Ravi runs every step. Each block names its host. Every command has its expected output in a comment. The API is in [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md).

The collector reads PDU outlets 1, 2, 3, 6 and 12 only. It can only read: a code allowlist, and a view-only account. Other teams' servers are on the same PDU, so do not give the account any other privilege.

## 0. Variables

Run this block first, in every new shell, on the KVM and on galileo. The values come from [lab-parameters.md](lab-parameters.md).

**KVM and galileo**

```bash
GALILEO=192.168.8.35; JOULE=192.168.206.82; KEPLER=192.168.206.238; PDU=192.168.10.72; GALILEO_CLUSTER=192.168.206.200   # lab addresses. Expected: no output
```

## 1. Setup map

| Item | Place, from the install of 2026-12-16 | Source in the repository |
|---|---|---|
| Code | galileo `/opt/ocloud-pdu`, `pdu_collector/VERSION` = `8a5a19a` | `pdu_collector/`, `agent/__init__.py`, `agent/util.py`, `agent/store.py`, `agent/window.py`, `agent/api/__init__.py`, `agent/api/auth.py` |
| Outlet map, pin, poll rate, listen addresses | galileo `/etc/ocloud-pdu/outlets.ini`, mode 644, no secret | `pdu_collector/outlets.ini.example` |
| PDU login | galileo `/etc/ocloud-pdu/pdu-credentials.ini`, mode 600, user `ravi`. Never print it. | not in the repository |
| Token | galileo `/etc/ocloud-pdu/token`, mode 600, the agent token | not in the repository |
| Service | galileo `/etc/systemd/system/ocloud-pdu-collector.service`, enabled | `pdu_collector/ocloud-pdu-collector.service` |
| Logs | `journalctl -u ocloud-pdu-collector` on galileo | |
| API, KVM side | `http://192.168.8.35:5020`: `/healthz` open, `/window` and `/metrics` with the token | [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md) |
| API, cluster side | `http://192.168.206.200:5020`, the same routes (for Prometheus later) | |
| PDU side | User `ravi`, role `view` (only "Unrestricted View Privileges"). Outlets read: 1, 2, 3, 6, 12. Event log: Maintenance, then View Event Log. | |

The collector does not listen on other interfaces of galileo, for example the controller network 10.10.10.1 or the PDU network.

Service commands on galileo: `systemctl status ocloud-pdu-collector`, `systemctl stop ocloud-pdu-collector`, `systemctl restart ocloud-pdu-collector`. A stop changes nothing on the PDU.

### 1.1 Check in 2 minutes

**galileo**

```bash
systemctl is-active ocloud-pdu-collector; systemctl is-enabled ocloud-pdu-collector   # Expected: active, enabled
journalctl -u ocloud-pdu-collector -n 3 --no-pager   # Expected: ... outlets 1,2,3,6,12, poll every 5 s, serving on 192.168.8.35,192.168.206.200 port 5020, and no "poll failed" line
```

**KVM**

```bash
curl -s -m 5 http://"$GALILEO":5020/healthz   # Expected: "ok": true, "version": "8a5a19a", "poll_s": 5.0, newest_sample_age_s 0 to 5
T=$(date +%s); curl -s -m 20 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" "http://$GALILEO:5020/window?from=$((T-70))&to=$((T-10))" | python3 -c 'import json,sys; d=json.load(sys.stdin); print([(s["server"], s["mean_w"], s["coverage"], s["reason"]) for s in d["servers"]]); print([(r["ru"], r["mean_w"]) for r in d["rus"]])'   # Expected at kepler idle: kepler about 240 W, coverage 1.0, reason None; joule None, "server power not metered yet"; RU-A about 33 W; RU-B about 29 to 30 W
```

The idle values of 2026-12-16 (Ravi): kepler 239.6 to 239.9 W, RU-A 33.0 to 33.2 W, RU-B 29.4 to 29.9 W.

## 2. View-only user on the PDU

Do this in the PDU web interface, as an administrator, with the rack owner's OK. The menu names are from the PX4 user guide 4.3.11 (assumed: the screen shows the exact names). The lab uses the user `ravi` with the role `view` (2026-12-16). A dedicated service account is optional. It keeps the logins of the collector apart from the logins of a person in the PDU event log.

1. Open `https://192.168.10.72` in a browser on the KVM, and log in as an administrator.
2. Open User Management, then Roles. Make a role `view`.
3. Give the role only "Unrestricted View Privileges". Do not give "Switch Outlet" or any "Change" privilege.
4. Open the privilege list of `view`. Check that it holds one item: "Unrestricted View Privileges".
5. Open User Management, then Users. Make the user `ravi` with a long random password of letters and digits only.
6. Give the user only the role `view`. Remove any other role, for example "Operator". Leave SNMPv3 access off.
7. Log out. Log in as `ravi` in a private browser window.
8. Open the outlet page. Check that the outlet power is visible. Check that the switch buttons are absent, or that a switch attempt is refused. Do not switch an outlet to test it.

## 3. Checks on galileo

**galileo**

```bash
ss -ltn '( sport = :5020 )'   # port check. Expected: only the header line State Recv-Q Send-Q Local Address:Port Peer Address:Port
ip -4 -br addr | grep -E '192\.168\.8\.35|192\.168\.206\.200'   # both listen addresses. Expected: two lines
python3 --version   # Expected: Python 3.9.25
timedatectl show -p NTPSynchronized   # Expected: NTPSynchronized=yes
systemctl is-active firewalld   # Expected: inactive. If active, port 5020 must be open for 192.168.8.0/24 and 192.168.206.0/24.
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
read -r -p 'PDU user: ' U; read -rs -p 'PDU password: ' P; echo; printf '[pdu]\nuser = %s\npassword = %s\n' "$U" "$P" >| /etc/ocloud-pdu/pdu-credentials.ini; unset U P   # type ravi and its password. Expected: no output
stat -c '%a %n' /etc/ocloud-pdu/pdu-credentials.ini /etc/ocloud-pdu/token   # Expected: 600 for both
```

The shell of galileo has `noclobber` set, so the write uses `>|`. The password must hold letters and digits only (Ravi, 2026-12-16). The collector reads `%`, `#`, `;` and inner spaces as typed (`pdu_collector/config.py:71`). But an INI reader with interpolation, for example a manual check with the default `configparser`, stops at `%`.

Pin the certificate of the PDU. The PDU keeps its certificate (no change on the PDU). The collector stores its SHA-256 fingerprint and refuses any other certificate before it sends anything (TD80). Read the fingerprint on two paths, because the PX4 web page can show no SHA-256 fingerprint:

**KVM**

```bash
openssl s_client -connect "$PDU":443 </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256   # read-only TLS handshake. Expected: sha256 Fingerprint=6A:91:8D:AB:... (32 pairs)
```

**galileo**

```bash
openssl s_client -connect "$PDU":443 </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256   # Expected: the same 32 pairs as on the KVM
```

The two values must be equal. Two equal values from two hosts show that galileo spoke to the PDU itself. Then write the pin as 64 hex digits:

**galileo**

```bash
FP=$(openssl s_client -connect "$PDU":443 </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256 | cut -d= -f2 | tr -d ':'); echo "${#FP}"   # Expected: 64
sed -i "s/^pin_sha256 =.*/pin_sha256 = ${FP:?no fingerprint read}/" /etc/ocloud-pdu/outlets.ini && grep '^pin_sha256' /etc/ocloud-pdu/outlets.ini   # Expected: pin_sha256 = 6a918dab... (64 hex digits)
```

The fingerprint is not a secret; [lab-parameters.md](lab-parameters.md) holds it. If the PDU gets a new certificate, the collector stops with `does not match pin_sha256`. Then read and compare the new fingerprint as above, and restart the service.

Before the first start, check that the login is the view-only user. Stop if a line differs:

**galileo**

```bash
grep -c '^user = ravi$' /etc/ocloud-pdu/pdu-credentials.ini   # the view-only user. Expected: 1
grep -c '^user = admin$' /etc/ocloud-pdu/pdu-credentials.ini   # Expected: 0
```

Start the service:

**galileo**

```bash
install -m 644 /opt/ocloud-pdu/pdu_collector/ocloud-pdu-collector.service /etc/systemd/system/ && systemctl daemon-reload   # Expected: no output
systemctl start ocloud-pdu-collector && sleep 5 && systemctl is-active ocloud-pdu-collector   # Expected: active
journalctl -u ocloud-pdu-collector -n 5 --no-pager   # Expected: ... outlets 1,2,3,6,12, poll every 5 s, serving on 192.168.8.35,192.168.206.200 port 5020
systemctl enable ocloud-pdu-collector   # start after a reboot. Expected: Created symlink ...
```

## 5. First checks

Wait about 75 s after a start. A window that begins before the first sample gets HTTP 410 with `"error": "the window starts before the oldest sample"` (`pdu_collector/collector.py:139`). That answer has no `servers` key, so the check below then fails in Python. From the KVM, with kepler at idle (no gNB):

**KVM**

```bash
curl -s -m 5 http://"$GALILEO":5020/healthz   # open route. Expected: {"ok": true, "ts": ..., "version": "8a5a19a", "poll_s": 5.0, "newest_sample_age_s": 0 to 5}
curl -s -m 5 -o /dev/null -w '%{http_code}\n' http://"$GALILEO":5020/metrics   # without the token. Expected: 401
T=$(date +%s); curl -s -m 20 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" "http://$GALILEO:5020/window?from=$((T-70))&to=$((T-10))" | python3 -c 'import json,sys; d=json.load(sys.stdin); print([(s["server"], s["mean_w"], s["coverage"], s["reason"]) for s in d["servers"]]); print([(r["ru"], r["mean_w"]) for r in d["rus"]])'   # Expected: kepler about 240 W, coverage 1.0, reason None; joule None with "server power not metered yet"; RU-A about 33 W, RU-B about 29 to 30 W
```

After 24 h, check the integration against the PDU Wh counter:

**KVM**

```bash
curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://"$GALILEO":5020/metrics | grep meter_energy_ratio   # Expected: each value from 0.99 to 1.01
```

After the first hour, open the PDU event log in the web interface (Maintenance, then View Event Log). Check two things:

1. `ravi` logged in once for each start of the collector, not for each poll. The `admin` logins from 06:28 to 06:31 UTC on 2026-12-16 are the first start (tracker, section 2.1).
2. The log has no outlet switch and no change of a setting by `ravi` or `admin` in that time.

### 5.1 Results of the first day

| Check (Ravi, 2026-12-17) | Result |
|---|---|
| PDU event log | Clean: one login of the view-only account for each start of the collector, no outlet switch, no change of a setting |
| Failed polls | 0 |
| `newest_sample_age_s` | 0.29 s |

The energy ratio after 24 h is the integrated energy divided by the PDU Wh counter, over spans without a gap ([pdu-collector-api.md](../2-interfaces/pdu-collector-api.md), section 3). This is one period of 24 h. All values are inside the target of 0.99 to 1.01, which was set before the check. Both values come from the same PDU sensors. So the ratio checks the integration, not the accuracy of the meter. The four ratios are recorded in the session report; raw output not kept.

| Outlet | Device | `outlet_meter_energy_ratio` |
|---|---|---|
| 1 | RU-A | 1.0000290 |
| 2 | RU-B | 1.0000674 |
| 6 | kepler | 0.9998663 |
| 12 | joule, spare power supply | 0.9996863 |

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

The view-only user stays until Ravi decides to remove it.

## 9. References

- [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md), [lab-parameters.md](lab-parameters.md), [design.md](../1-overview/design.md) TD68, TD69 and TD75 to TD80.
- Raritan PX4 user guide 4.3.11: https://cdn1.raritan.com/download/pdu-g4/4.3.11/PDU_G4_UG_H1_4.3.11.pdf
- Code: `pdu_collector/`, `tests/test_pdu_collector.py`.
