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

**Date:** the evening of 2026-12-20, moved forward from 2026-12-23 (TD69). **State:** plan, nothing changed. Ravi runs every step. Ravi manages the PDU and approves the load check. The steps marked **HOST CHANGE** change a live system. The reason for the change is in [pdu-slope-bias.md](../4-reports/pdu-slope-bias.md).

### 6.1 Settings and rules

| Item | Now | New | Change |
|---|---|---|---|
| Collector code, galileo `/opt/ocloud-pdu` | `8a5a19a` | `99c8806` | **Code**, the fix of TB63. Only `pdu_collector/collector.py` differs. One restart starts the new code and the new poll rate |
| Collector `poll_s`, galileo `/etc/ocloud-pdu/outlets.ini` | 5 | 1 | **Setting**, in the same step |
| Prometheus `scrape.interval`, application `ocloud-prometheus` | 5 s | 1 s | **Setting**, user override. Only the PDU job uses it. The agent job has its own values, `agents.interval` 1 s and `agents.timeout` 800 ms |
| Prometheus `scrape.timeout` | 4 s | 800 ms | **Setting**, in the same command. Prometheus refuses a timeout above the interval |
| Fork `pdu_interval`, chart value `o2ims.prometheus.pduInterval` | 5 | 1 | **Setting**, user override of `oran-o2`, then a delete of the `o2api` pod |
| Interval of the job `preinstalled-server-power` | 5 | 1 | By itself at the start of the fork (`o2ims/performance/store.py:86-89`) |
| Fork gap limit, 2 intervals + 1 s (`o2ims/performance/psm.py:365`) | 11 s | 3 s | By itself, from `pdu_interval`. A longer pause adds a mark to the report. FOCOM returns the mark, but the mark does not refuse a window |
| ETHOS and FOCOM gap rule, `MAX_GAP_S` | 15 s | 15 s | None. Live in ETHOS `1951afd` and FOCOM `3319884`. The rule counts seconds, so it does not depend on the poll rate |
| ETHOS and FOCOM reset rule (TB65) | Live | Live | None. A window across a collector restart has no server energy, with the reason `collector restarted` |
| FOCOM `complete` | First sample at or after the end, or the end plus 15 s | The same | None. Live in FOCOM `3319884` |
| Arrival of that first sample in FOCOM, calculated maximum after the end | 26 s | 22 s | By itself: interval, window 10 s, lag 10 s and tick 1 s. Without a sample it is 36 s |
| ETHOS wait limit for FOCOM | 40 s | 40 s | None. It covers the 22 s and the 36 s |
| ETHOS and FOCOM `MARGIN_S` | 20 s | 20 s | None. It is longer than the gap limit |
| Collector flag `short_window`, 10 intervals | 50 s | 10 s | By itself |
| Collector back-off after 3 and 6 errors | 5 s, 30 s | 5 s, 30 s | None |
| Collector memory, 6 h | 4 330 entries | 21 610 entries | By itself. `/metrics` takes 3 ms and `/window` 4 ms with full memory (KVM, 2026-12-20) |
| FOCOM store, 30 days | about 350 MB | about 560 MB | None. The volume is 1 GiB |
| Expected text in this guide: version, `poll_s` and `poll every 5 s` | `8a5a19a`, 5 | `99c8806`, 1 | Document change after the checks |

Effect of the 15 s rule at a 1 s poll:

- A failed poll can take about 8 s, because the client tries twice with a timeout of 4 s (calculated, `pdu_collector/client.py:87-98`). One failed poll thus stays below 15 s, and the window stays usable.
- Two such polls in a row can pass 15 s. The back-off of 30 s always passes it. ETHOS and FOCOM then refuse the server energy of that window.
- With the fix of TB63, the counter holds the last power over a gap that the rule accepts.

Order: collector, then Prometheus, then O2ims. A rollback uses the reverse order. With `pdu_interval` 1 and samples every 5 s, the fork marks each report as incomplete.

Applications and names:

| Item | Prometheus | O2ims | Agent, not changed |
|---|---|---|---|
| StarlingX application | `ocloud-prometheus` | `oran-o2` | `ocloud-telemetry` |
| Chart | `ocloud-prometheus` | `oran-o2` | `ocloud-telemetry-agent` |
| Namespace | `ocloud-telemetry` | `oran-o2` | `ocloud-telemetry` |

Flux names a HelmChart object with the namespace and the release. So `ocloud-telemetry-ocloud-prometheus` in the cluster events is the chart of the application `ocloud-prometheus`. The plan does not apply `ocloud-telemetry`, so the agent pods do not restart.

### 6.2 Load on the PDU

| Request | At 5 s | At 1 s |
|---|---|---|
| Power: one bulk request, one `getReading` for each of 5 outlets | 0.2 requests each second | 1 request each second |
| Readings for each outlet | 0.2 each second | 1 each second |
| Quality: one bulk request of up to 20 readings | 1 each 60 s | 1 each 60 s |
| Login | 1 at each start | 1 at each start |

### 6.3 Preparation and load check

Open three terminals on the KVM: one stays on the KVM, one goes to galileo, and one goes to the active controller. Paste one block at a time. Every `kubectl` command of this section runs on the active controller, where `kubectl` worked on 2026-12-20 (Ravi).

**KVM**, terminal 1. Run this block again in every new KVM shell. On a later day, set `D` to the folder of the first day.

```bash
GALILEO=192.168.8.35; PROM=http://192.168.206.202:30909   # galileo, and the Prometheus node port on worker-1. Expected: no output
D=~/o2-evidence/$(date -u +%F)-pdu-1s; mkdir -p "$D"; echo "$D"   # the evidence folder. Expected: /home/oai-gnb/o2-evidence/<UTC date>-pdu-1s
```

The node port answers on each node, so the address stays correct when the pod moves to worker-0.

**KVM**, terminal 2. Paste this line alone.

```bash
ssh root@192.168.8.35   # Expected: the root prompt of galileo
```

**KVM**, terminal 3. Paste this line alone.

```bash
ssh -J root@192.168.8.35 sysadmin@10.10.10.2   # Expected: the prompt of the active controller
```

**Active controller**, terminal 3. These lines only read.

```bash
source /etc/platform/openrc   # Expected: no output
system application-list | grep -E ' (ocloud-prometheus|ocloud-telemetry|oran-o2) '   # Expected: three lines, each applied and completed: 24.09-1, 24.09-2 and 24.09-25.perf2
system helm-override-list ocloud-prometheus   # Expected: chart ocloud-prometheus, namespace ocloud-telemetry
system helm-override-list oran-o2   # Expected: chart oran-o2, namespace oran-o2
kubectl -n ocloud-telemetry get pods -o wide   # Expected: two agent pods and one Prometheus pod, Running. Note the AGE and RESTARTS of the agent pods
kubectl -n oran-o2 get pods -l app=o2api -o wide   # Expected: one pod Running, NODE worker-0 or worker-1
```

Stop if a line differs.

The load check runs next to the live collector for 120 s, so the PDU gets 1.2 requests each second. It uses the read-only client and the view-only account, and it reads only outlets 1, 2, 3, 6 and 12. It changes no file except its own output in `/root`. It adds one login to the PDU event log. The users of CortexDC read the same PDU.

**KVM**, terminal 1

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # Expected: {"held": false, ...}. If true, stop here.
```

**galileo**, terminal 2 (new load on the PDU)

```bash
cd /opt/ocloud-pdu && python3 - <<'PY' | tee /root/pdu-load-check.txt
import time
from pdu_collector.config import Config
from pdu_collector.main import build
cfg = Config("/etc/ocloud-pdu/outlets.ini")
client = build(cfg)
took, errors, seen, new_at = [], 0, None, []
for _ in range(120):
    start = time.monotonic()
    try:
        stamp = client.read_power()[6]["timestamp"]
        if stamp != seen:
            seen = stamp
            new_at.append(start)
    except Exception as e:
        errors += 1
        print("error:", type(e).__name__)
        if errors == 3:
            break
    took.append(time.monotonic() - start)
    time.sleep(max(0.0, 1.0 - took[-1]))
took.sort()
pause = max((b - a for a, b in zip(new_at, new_at[1:])), default=0.0)
print("polls %d, errors %d, new readings %d" % (len(took), errors, len(new_at)))
print("answer time: median %.3f s, longest %.3f s; longest pause between new readings %.1f s"
      % (took[len(took) // 2], took[-1], pause))
PY
# Expected after 2 minutes: polls 120, errors 0, new readings 115 to 120; longest answer below 0.8 s; longest pause below 3 s
journalctl -u ocloud-pdu-collector --since '-5 min' --no-pager | grep -c 'poll failed'   # the live collector had no error. Expected: 0
```

**KVM**, terminal 1

```bash
scp root@"$GALILEO":/root/pdu-load-check.txt "$D/"   # keep the output. Expected: pdu-load-check.txt  100% ...
```

Stop the plan if a line differs. Ask the users of CortexDC if their PDU data had a gap in these 2 minutes. "New readings" near 120 also confirms that the PDU measures each second.

### 6.4 Change

Run the lock check of section 6.3 before each of the three steps. No job must run until section 6.5 is done. If a value differs from the expected one, go to section 6.6.

#### Step 1: collector code and poll rate

Pack the code of commit `99c8806` on the KVM. The fixed commit gives a fixed version text.

**KVM**, terminal 1

```bash
cd ~/ocloud-telemetry-agent   # Expected: no output
CODE="pdu_collector agent/__init__.py agent/util.py agent/store.py agent/window.py agent/api/__init__.py agent/api/auth.py"   # the files of section 4. Expected: no output
git diff --quiet 99c8806 main -- $CODE; echo $?   # main has the same collector code. Expected: 0
git archive --format=tar.gz --add-virtual-file=pdu_collector/VERSION:99c8806 -o ~/ocloud-pdu-99c8806.tgz 99c8806 $CODE   # Expected: no output
tar -tzf ~/ocloud-pdu-99c8806.tgz | wc -l   # Expected: 18
scp ~/ocloud-pdu-99c8806.tgz root@"$GALILEO":/root/   # Expected: ocloud-pdu-99c8806.tgz  100% ...
curl -s -m 5 http://127.0.0.1:8081/lock   # Expected: {"held": false, ...}. If true, stop here.
```

Back up the old code and the old settings. These lines do not touch the running collector.

**galileo**, terminal 2

```bash
[ -e /root/ocloud-pdu-8a5a19a ] || cp -a /opt/ocloud-pdu /root/ocloud-pdu-8a5a19a   # code backup, made once. Expected: no output
cat /root/ocloud-pdu-8a5a19a/pdu_collector/VERSION; echo   # Expected: 8a5a19a. If it differs, stop.
[ -e /root/outlets.ini.before-1s ] || cp -p /etc/ocloud-pdu/outlets.ini /root/outlets.ini.before-1s   # settings backup, no secret. Expected: no output
grep '^poll_s' /root/outlets.ini.before-1s   # Expected: poll_s = 5
```

**HOST CHANGE.** The single restart starts the new code at the new poll rate. It clears the 6 h of data of the collector, and its counters start at 0. The token, the PDU login and the unit file do not change.

**galileo**, terminal 2

```bash
tar -xzf /root/ocloud-pdu-99c8806.tgz -C /opt/ocloud-pdu && cat /opt/ocloud-pdu/pdu_collector/VERSION; echo   # Expected: 99c8806
grep -c 'self.last = None' /opt/ocloud-pdu/pdu_collector/collector.py   # the fix of TB63 is present (the old code gives 2). Expected: 1
sed -i 's/^poll_s = 5$/poll_s = 1/' /etc/ocloud-pdu/outlets.ini && grep '^poll_s' /etc/ocloud-pdu/outlets.ini   # Expected: poll_s = 1
systemctl restart ocloud-pdu-collector && sleep 10 && systemctl is-active ocloud-pdu-collector   # Expected: active
journalctl -u ocloud-pdu-collector -n 3 --no-pager   # Expected: ... outlets 1,2,3,6,12, poll every 1 s, serving on 192.168.8.35,192.168.206.200 port 5020
sleep 120; journalctl -u ocloud-pdu-collector --since '-2 min' --no-pager | grep -c 'poll failed'   # Expected: 0
```

**KVM**, terminal 1

```bash
curl -s -m 5 http://"$GALILEO":5020/healthz | tee "$D/healthz-step1.json"; echo   # Expected: "ok": true, "version": "99c8806", "poll_s": 1.0, newest_sample_age_s 0 to 2
```

#### Step 2: Prometheus

**HOST CHANGE.** The configuration checksum of the Deployment changes, so the Prometheus pod starts again by itself. The data of the PDU and of both agents has a gap of about 2 minutes. The agent pods do not restart.

**KVM**, terminal 1

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # Expected: {"held": false, ...}. If true, stop here.
```

**Active controller**, terminal 3

```bash
source /etc/platform/openrc   # Expected: no output
[ -e ~/prometheus-overrides-before-1s.txt ] || system helm-override-show ocloud-prometheus ocloud-prometheus ocloud-telemetry > ~/prometheus-overrides-before-1s.txt; grep -c 'ocloud-prometheus' ~/prometheus-overrides-before-1s.txt   # backup, made once. Expected: 1 or more
system helm-override-update ocloud-prometheus ocloud-prometheus ocloud-telemetry --reuse-values --set scrape.interval=1s --set scrape.timeout=800ms   # Expected: a table with user_overrides scrape: interval: 1s, timeout: 800ms
system application-apply ocloud-prometheus   # Expected: a table with status applying
for i in $(seq 1 60); do sleep 5; s=$(system application-list | awk -F'|' '/ ocloud-prometheus /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; done   # Expected last line: ... applied | completed
```

Flux can update the objects after the status `applied`. Wait for the new configuration, then for the pod:

**Active controller**, terminal 3

```bash
for i in $(seq 1 36); do n=$(kubectl -n ocloud-telemetry get cm ocloud-prometheus-config -o jsonpath='{.data.prometheus\.yml}' | grep -c 'scrape_interval: 1s'); echo "$(date +%T) $n"; [ "$n" = 2 ] && break; sleep 5; done   # 1 is the agent job alone. Expected last line: 2
sleep 10; kubectl -n ocloud-telemetry rollout status deploy/ocloud-prometheus --timeout=300s   # only waits. Expected: successfully rolled out
kubectl -n ocloud-telemetry get pods -o wide   # Expected: a new Prometheus pod Running on worker-0 or worker-1. The agent pods have the RESTARTS of section 6.3 and no new AGE
```

Wait one minute for the first scrapes. Then:

**KVM**, terminal 1

```bash
curl -s -m 10 -K <(printf 'user = "ethos:%s"\n' "$(cat ~/.ocloud-prometheus-password)") "$PROM/api/v1/targets" | python3 -c 'import json,sys; [print(t["labels"]["job"], t["health"], t["scrapeInterval"], t["scrapeTimeout"], round(t["lastScrapeDuration"], 3)) for t in json.load(sys.stdin)["data"]["activeTargets"]]' | tee "$D/targets.txt"   # Expected: ocloud-agent up 1s 800ms twice, pdu-collector up 1s 800ms, each duration below 0.8
```

#### Step 3: O2ims

**HOST CHANGE.** The pod starts again, so O2ims does not answer for a short time. `--reuse-values` is mandatory, because the command deletes all other overrides without it. The override output holds keys, so it goes to a private file or to `/dev/null`.

**KVM**, terminal 1

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # Expected: {"held": false, ...}. If true, stop here.
```

**Active controller**, terminal 3

```bash
[ -e ~/oran-o2-overrides-before-1s.txt ] || (umask 077; system helm-override-show oran-o2 oran-o2 oran-o2 > ~/oran-o2-overrides-before-1s.txt)   # backup, holds keys: never print or copy it. Expected: no output
stat -c '%a' ~/oran-o2-overrides-before-1s.txt   # Expected: 600
keys() { system helm-override-show oran-o2 oran-o2 oran-o2 | grep -oE '(applicationconfig|servercrt|serverkey|smocacrt|tokenPrefix|pduInterval)' | sort | uniq -c; }; keys   # names only. Expected: applicationconfig, servercrt, serverkey, smocacrt and tokenPrefix
system helm-override-update oran-o2 oran-o2 oran-o2 --reuse-values --set o2ims.prometheus.pduInterval=1 > /dev/null; echo $?   # Expected: 0
keys   # Expected: the same names with the same counts, and pduInterval. If a name is absent, do not apply: stop and report.
```

Apply only when all names are present:

**Active controller**, terminal 3

```bash
system application-apply oran-o2 > /dev/null; echo $?   # Expected: 0
for i in $(seq 1 60); do sleep 5; s=$(system application-list | awk -F'|' '/ oran-o2 /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; done   # Expected last line: ... applied | completed
for i in $(seq 1 36); do v=$(kubectl -n oran-o2 get cm oran-o2-application-config -o jsonpath='{.binaryData.config\.json}' | base64 -d | grep '^pdu_interval'); echo "$(date +%T) $v"; [ "$v" = "pdu_interval = 1" ] && break; sleep 5; done   # prints this one key only. Expected last line: pdu_interval = 1
```

If the last line still shows 5 after 3 minutes, the site configuration has its own `[PROMETHEUS]` section. The chart then ignores the override. Do not delete the pod. Use section 6.6.

The override changes only the ConfigMap, and the pod mounts `o2app.conf` with `subPath`. So the running pod keeps the old file. Delete the pod: the Deployment makes a new one, and the managed Deployment does not change.

**Active controller**, terminal 3

```bash
kubectl -n oran-o2 delete pod -l app=o2api   # waits until the old pod is gone. Expected: pod "o2api-..." deleted
kubectl -n oran-o2 rollout status deploy/o2api --timeout=300s   # only waits. Expected: successfully rolled out
kubectl -n oran-o2 get pods -l app=o2api -o wide   # Expected: one new pod, all containers ready, Running, NODE worker-0 or worker-1
kubectl -n oran-o2 exec deploy/o2api -c watcher -- grep '^pdu_interval' /configs/o2app.conf   # Expected: pdu_interval = 1
```

**Active controller**, terminal 3

```bash
sleep 150; kubectl -n oran-o2 exec deploy/o2api -c postgres -- sh -c 'psql -U "$POSTGRES_USER" -d o2ims -tAc "select consumer_job_id, collection_interval, status from perf_job order by 1"'   # Expected: preinstalled-cpu-energy|1|RUNNING and preinstalled-server-power|1|RUNNING
kubectl -n oran-o2 logs deploy/o2api -c watcher --since=2m | grep -c 'report sent'   # one report each 10 s. Expected: about 12
```

If the new pod runs on worker-0 and the count is 0, the path from worker-0 to FOCOM is the first suspect. It has no test yet ([tracker.md](../tracker.md), section 3).

### 6.5 Checks after the change

Wait 10 minutes after step 3. No job must run, and no gNB must run on kepler.

**KVM**, terminal 1

```bash
curl -s -m 5 http://"$GALILEO":5020/healthz | tee "$D/healthz.json"; echo   # Expected: "version": "99c8806", "poll_s": 1.0, newest_sample_age_s 0 to 2
cd ~/o2-focom-nfo   # Expected: no output
~/ravi-ethos-rApp/.venv/bin/python -B focom/tools/compare_energy.py l2 2>&1 | tee "$D/l2.txt"   # Expected: 10 lines that end with "same", then: L2 passed. Each count is about 40 (about 24 at 5 s, calculated)
~/ravi-ethos-rApp/.venv/bin/python -B focom/tools/compare_energy.py l3 2>&1 | tee "$D/l3.txt"   # Expected: 9 lines with "Prometheus 1.000000 ok" and "/window ... ok", then: L3 passed
curl -s -m 10 -G -K <(printf 'user = "ethos:%s"\n' "$(cat ~/.ocloud-prometheus-password)") "$PROM/api/v1/query" --data-urlencode 'query=ocloud_telemetry_pdu_outlet_power_watts{outlet="6"}[10m]' > "$D/outlet6.json"   # Expected: no output
python3 -c 'import json,sys; t=[float(v[0]) for v in json.load(open(sys.argv[1]))["data"]["result"][0]["values"]]; g=[b-a for a,b in zip(t,t[1:])]; print(len(t), "samples, longest pause %.1f s, pauses above 3 s: %d, above 15 s: %d" % (max(g), sum(x > 3 for x in g), sum(x > 15 for x in g)))' "$D/outlet6.json" | tee "$D/pauses.txt"   # Expected: about 540 to 600 samples, pauses above 3 s: 0, above 15 s: 0
```

A pause above 3 s adds a mark to the report. A pause above 15 s makes the window not usable.

**galileo**, terminal 2

```bash
journalctl -u ocloud-pdu-collector --since '-1 hour' --no-pager | grep -c 'poll failed'   # run it after 1 hour and after 24 hours. Expected: 0
```

After 24 h, repeat the energy ratio check of section 5 (0.99 to 1.01). Look at the PDU event log: one login for each start of the collector and one for the load check. Then update sections 1 and 5 of this guide, [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md) and the FOCOM design.

### 6.6 Rollback

Run the lock check of section 6.3 first. Undo only the steps that were done, in this order: O2ims, Prometheus, collector. Each block is a **HOST CHANGE**.

#### Undo step 3: O2ims

**Active controller**, terminal 3

```bash
source /etc/platform/openrc   # Expected: no output
system helm-override-update oran-o2 oran-o2 oran-o2 --reuse-values --set o2ims.prometheus.pduInterval=5 > /dev/null; echo $?   # Expected: 0
system application-apply oran-o2 > /dev/null; echo $?   # Expected: 0
for i in $(seq 1 60); do sleep 5; s=$(system application-list | awk -F'|' '/ oran-o2 /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; done   # Expected last line: ... applied | completed
for i in $(seq 1 36); do v=$(kubectl -n oran-o2 get cm oran-o2-application-config -o jsonpath='{.binaryData.config\.json}' | base64 -d | grep '^pdu_interval'); echo "$(date +%T) $v"; [ "$v" = "pdu_interval = 5" ] && break; sleep 5; done   # Expected last line: pdu_interval = 5
```

**Active controller**, terminal 3

```bash
kubectl -n oran-o2 delete pod -l app=o2api   # Expected: pod "o2api-..." deleted
kubectl -n oran-o2 rollout status deploy/o2api --timeout=300s   # only waits. Expected: successfully rolled out
kubectl -n oran-o2 get pods -l app=o2api -o wide   # Expected: one new pod Running, NODE worker-0 or worker-1
kubectl -n oran-o2 exec deploy/o2api -c watcher -- grep '^pdu_interval' /configs/o2app.conf   # Expected: pdu_interval = 5
```

#### Undo step 2: Prometheus

**Active controller**, terminal 3

```bash
source /etc/platform/openrc   # Expected: no output
system helm-override-update ocloud-prometheus ocloud-prometheus ocloud-telemetry --reuse-values --set scrape.interval=5s --set scrape.timeout=4s   # Expected: a table with interval: 5s, timeout: 4s
system application-apply ocloud-prometheus   # Expected: a table with status applying
for i in $(seq 1 60); do sleep 5; s=$(system application-list | awk -F'|' '/ ocloud-prometheus /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; done   # Expected last line: ... applied | completed
for i in $(seq 1 36); do n=$(kubectl -n ocloud-telemetry get cm ocloud-prometheus-config -o jsonpath='{.data.prometheus\.yml}' | grep -c 'scrape_interval: 5s'); echo "$(date +%T) $n"; [ "$n" = 1 ] && break; sleep 5; done   # Expected last line: 1
sleep 10; kubectl -n ocloud-telemetry rollout status deploy/ocloud-prometheus --timeout=300s   # only waits. Expected: successfully rolled out
```

#### Undo step 1: collector

Put the old code back only if the new code has a fault. The fix of TB63 is also correct at a 5 s poll. `\cp` skips a shell alias that asks before each overwrite.

**galileo**, terminal 2 (only for a fault in the new code)

```bash
\cp -a /root/ocloud-pdu-8a5a19a/. /opt/ocloud-pdu/ && cat /opt/ocloud-pdu/pdu_collector/VERSION; echo   # Expected: 8a5a19a
```

**galileo**, terminal 2

```bash
\cp -p /root/outlets.ini.before-1s /etc/ocloud-pdu/outlets.ini && grep '^poll_s' /etc/ocloud-pdu/outlets.ini   # Expected: poll_s = 5
systemctl restart ocloud-pdu-collector && sleep 10 && systemctl is-active ocloud-pdu-collector   # starts the code and the settings now on disk. Expected: active
journalctl -u ocloud-pdu-collector -n 3 --no-pager   # Expected: ... poll every 5 s ...
```

**KVM**, terminal 1

```bash
curl -s -m 5 http://"$GALILEO":5020/healthz; echo   # Expected: "poll_s": 5.0, and the version now on galileo: 99c8806, or 8a5a19a after the code rollback
```

If only the PDU has errors, undo step 1 first, because that alone removes the load. Then undo steps 3 and 2 before the next job.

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
