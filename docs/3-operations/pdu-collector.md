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

**Date:** 2026-12-23 (TD69). **State:** plan, nothing changed. The steps marked **HOST CHANGE** need Ravi's approval. The reason for the change is in [pdu-slope-bias.md](../4-reports/pdu-slope-bias.md).

### 6.1 Settings and rules

| Item | Now | New | Change |
|---|---|---|---|
| Collector `poll_s`, galileo `/etc/ocloud-pdu/outlets.ini` | 5 | 1 | **Setting**, then a restart of `ocloud-pdu-collector` |
| Prometheus `scrape.interval` (chart `ocloud-prometheus`) | 5 s | 1 s | **Setting**, user override. Only the PDU job uses it |
| Prometheus `scrape.timeout` | 4 s | 800 ms | **Setting**, in the same command. Prometheus refuses a timeout above the interval |
| Fork `pdu_interval`, chart value `o2ims.prometheus.pduInterval` | 5 | 1 | **Setting**, user override of `oran-o2`, then a restart of the pod |
| Interval of the job `preinstalled-server-power` | 5 | 1 | By itself at the start of the fork (`store.py:87-89`) |
| Fork gap limit, 2 intervals + 1 s (`psm.py`, `_gaps`) | 11 s | 3 s | By itself, from `pdu_interval` |
| ETHOS and FOCOM gap rule, more than 3 intervals (`GAP_INTERVALS`) | 15 s | 3 s, or 15 s with the new rule | Decided on 2026-12-20: a gap is more than 15 s without a sample. In work in ETHOS and FOCOM, and live before this change |
| FOCOM "no later sample" rule, 2 intervals | 10 s | 2 s | By itself, from the median |
| ETHOS and FOCOM `MARGIN_S` | 20 s | 20 s | None |
| ETHOS wait limit for FOCOM | 40 s | 40 s | None. The calculated maximum falls from 26 s to 22 s |
| Collector flag `short_window`, 10 intervals | 50 s | 10 s | By itself |
| Collector back-off after 3 and 6 errors | 5 s, 30 s | 5 s, 30 s | None |
| Collector memory, 6 h | 4 330 entries | 21 610 entries | By itself. `/metrics` takes 3 ms and `/window` 4 ms with full memory (KVM, 2026-12-20) |
| FOCOM store, 30 days | about 350 MB | about 560 MB | None. The volume is 1 GiB |
| Expected text in this guide: `poll_s` and `poll every 5 s` | 5 | 1 | Document change after the checks |

The code of TB63 is not on galileo yet. Before step 1 of section 6.4, do the first block of section 4 without its last line. Then do only the first line of the second block. The restart of step 1 then starts the new code.

Order: collector, then Prometheus, then the fork. A rollback uses the reverse order. With `pdu_interval` 1 and samples every 5 s, the fork marks each report as incomplete.

The shorter gap rule is a risk. At 1 s, a pause of more than 3 s makes a server window not usable in ETHOS and FOCOM. The timeout of one poll is 4 s, so one slow answer is enough. The load check shows how often this happens.

### 6.2 Load on the PDU

| Request | At 5 s | At 1 s |
|---|---|---|
| Power: one bulk request, one `getReading` for each of 5 outlets | 0.2 requests each second | 1 request each second |
| Readings for each outlet | 0.2 each second | 1 each second |
| Quality: one bulk request of up to 20 readings | 1 each 60 s | 1 each 60 s |
| Login | 1 at each start | 1 at each start |

### 6.3 Load check before the change

This check runs next to the live collector for 120 s, so the PDU gets 1.2 requests each second. It uses the read-only client and the view-only account, and it reads only outlets 1, 2, 3, 6 and 12. It changes no file except its own output in `/root`. It adds one login to the PDU event log. Ask the rack owner first, and approve it because it is a new load on a shared PDU.

**KVM**

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # Expected: {"held": false, ...}. If true, stop here.
```

**galileo** (new load on the PDU)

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
# Expected: polls 120, errors 0, new readings 115 to 120; longest answer below 0.8 s; longest pause below 3 s
journalctl -u ocloud-pdu-collector --since '-5 min' --no-pager | grep -c 'poll failed'   # the live collector had no error. Expected: 0
```

Stop the plan if a line differs. Ask the users of CortexDC if their PDU data had a gap in these 2 minutes. "New readings" near 120 also confirms that the PDU measures each second.

### 6.4 Change

Run the lock check before each of the three steps. If a value differs from the expected one, go to section 6.6.

**KVM**

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # run it before steps 1, 2 and 3. Expected: {"held": false, ...}
```

Step 1. **HOST CHANGE**, collector. The restart clears its 6 h of data, and its counters start at 0.

**galileo**

```bash
cp -p /etc/ocloud-pdu/outlets.ini /root/outlets.ini.before-1s   # backup, no secret. Expected: no output
sed -i 's/^poll_s = 5$/poll_s = 1/' /etc/ocloud-pdu/outlets.ini && grep '^poll_s' /etc/ocloud-pdu/outlets.ini   # Expected: poll_s = 1
systemctl restart ocloud-pdu-collector && sleep 5 && journalctl -u ocloud-pdu-collector -n 1 --no-pager   # Expected: ... poll every 1 s ...
sleep 120; journalctl -u ocloud-pdu-collector --since '-2 min' --no-pager | grep -c 'poll failed'   # Expected: 0
```

Step 2. **HOST CHANGE**, Prometheus. The pod starts again, so the data has a gap of about 2 minutes.

**Active controller**

```bash
source /etc/platform/openrc   # Expected: no output
system helm-override-show ocloud-prometheus ocloud-prometheus ocloud-telemetry > ~/prometheus-overrides-before-1s.txt; echo $?   # backup. Expected: 0
system helm-override-update ocloud-prometheus ocloud-prometheus ocloud-telemetry --reuse-values --set scrape.interval=1s --set scrape.timeout=800ms   # Expected: a table with user_overrides scrape: interval: 1s, timeout: 800ms
system application-apply ocloud-prometheus   # Expected: a table with status applying
for i in $(seq 1 60); do s=$(system application-list | awk -F'|' '/ ocloud-prometheus /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; sleep 5; done   # Expected last line: ... applied | completed
```

**KVM**

```bash
WORKER=$(kubectl -n ocloud-telemetry get pod -l app=ocloud-prometheus -o jsonpath='{.items[0].status.hostIP}'); echo "$WORKER"   # Expected: the address of worker-0 or worker-1
curl -s -m 10 -K <(printf 'user = "ethos:%s"\n' "$(cat ~/.ocloud-prometheus-password)") "http://$WORKER:30909/api/v1/targets" | python3 -c 'import json,sys; [print(t["labels"]["job"], t["health"], t["scrapeInterval"], round(t["lastScrapeDuration"], 3)) for t in json.load(sys.stdin)["data"]["activeTargets"]]'   # Expected: ocloud-agent up 1s twice, pdu-collector up 1s, each duration below 0.8
```

Step 3. **HOST CHANGE**, O2ims. The pod starts again, so O2ims does not answer for a short time. `--reuse-values` is mandatory, because the command deletes all other overrides without it. The override output holds keys, so it goes to a private file or to `/dev/null`.

**Active controller**

```bash
(umask 077; system helm-override-show oran-o2 oran-o2 oran-o2 > ~/oran-o2-overrides-before-1s.txt)   # backup, holds keys: never print or copy it. Expected: no output
keys() { system helm-override-show oran-o2 oran-o2 oran-o2 | grep -oE '(applicationconfig|servercrt|serverkey|smocacrt|tokenPrefix|pduInterval)' | sort | uniq -c; }; keys   # names only. Expected: applicationconfig, servercrt, serverkey, smocacrt and tokenPrefix
system helm-override-update oran-o2 oran-o2 oran-o2 --reuse-values --set o2ims.prometheus.pduInterval=1 > /dev/null; echo $?   # Expected: 0
keys   # Expected: the same names, and pduInterval. If a name is absent, do not apply.
system application-apply oran-o2 > /dev/null; echo $?   # Expected: 0
for i in $(seq 1 60); do s=$(system application-list | awk -F'|' '/ oran-o2 /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; sleep 5; done   # Expected last line: ... applied | completed
```

The pod mounts `o2app.conf` with `subPath`, so a running pod keeps the old file. Restart it:

**KVM**

```bash
kubectl -n oran-o2 rollout restart deploy/o2api && kubectl -n oran-o2 rollout status deploy/o2api --timeout=300s   # Expected: successfully rolled out
kubectl -n oran-o2 exec deploy/o2api -c watcher -- grep pdu_interval /configs/o2app.conf   # Expected: pdu_interval = 1
sleep 120; kubectl -n oran-o2 exec deploy/o2api -c postgres -- sh -c 'psql -U "$POSTGRES_USER" -d o2ims -tAc "select consumer_job_id, collection_interval, status from perf_job order by 1"'   # Expected: preinstalled-cpu-energy|1|RUNNING and preinstalled-server-power|1|RUNNING
kubectl -n oran-o2 logs deploy/o2api -c watcher --since=2m | grep -c 'report sent'   # Expected: about 12
```

If the second line still shows 5, the site configuration has its own `[PROMETHEUS]` section. The chart then ignores the override. Stop and use section 6.6.

### 6.5 Checks after the change

Wait 10 minutes after step 3. No job must run, and no gNB must run on kepler.

**KVM**

```bash
D=~/o2-evidence/$(date -u +%F)-pdu-1s; mkdir -p "$D"; echo "$D"   # Expected: the new folder
curl -s -m 5 http://"$GALILEO":5020/healthz | tee "$D/healthz.json"   # Expected: "poll_s": 1.0, newest_sample_age_s 0 to 1
cd ~/o2-focom-nfo
~/ravi-ethos-rApp/.venv/bin/python -B focom/tools/compare_energy.py l2 2>&1 | tee "$D/l2.txt"   # Expected: 10 lines that end with "same", then: L2 passed. Each count is higher than at 5 s.
~/ravi-ethos-rApp/.venv/bin/python -B focom/tools/compare_energy.py l3 2>&1 | tee "$D/l3.txt"   # Expected: 9 lines with "Prometheus 1.000000 ok" and "/window ... ok", then: L3 passed
WORKER=$(kubectl -n ocloud-telemetry get pod -l app=ocloud-prometheus -o jsonpath='{.items[0].status.hostIP}'); curl -s -m 10 -G -K <(printf 'user = "ethos:%s"\n' "$(cat ~/.ocloud-prometheus-password)") "http://$WORKER:30909/api/v1/query" --data-urlencode 'query=ocloud_telemetry_pdu_outlet_power_watts{outlet="6"}[10m]' > "$D/outlet6.json"; python3 -c 'import json,sys; t=[float(v[0]) for v in json.load(open(sys.argv[1]))["data"]["result"][0]["values"]]; g=[b-a for a,b in zip(t,t[1:])]; print(len(t), "samples, longest pause %.1f s, pauses above 3 s: %d" % (max(g), sum(x > 3 for x in g)))' "$D/outlet6.json" | tee "$D/pauses.txt"   # Expected: about 540 to 600 samples, pauses above 3 s: 0
```

**galileo**

```bash
journalctl -u ocloud-pdu-collector --since '-1 hour' --no-pager | grep -c 'poll failed'   # run it after 1 hour and after 24 hours. Expected: 0
```

After 24 h, repeat the energy ratio check of section 5 (0.99 to 1.01). Look at the PDU event log: one login for each start of the collector and one for the load check. Then update sections 1 and 5 of this guide, [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md) and the FOCOM design.

### 6.6 Rollback

Run the lock check of section 6.4 first. Each line is a **HOST CHANGE**. Undo only the steps that were done, in this order.

**Active controller**

```bash
source /etc/platform/openrc   # Expected: no output
system helm-override-update oran-o2 oran-o2 oran-o2 --reuse-values --set o2ims.prometheus.pduInterval=5 > /dev/null; echo $?   # Expected: 0
system application-apply oran-o2 > /dev/null; echo $?   # wait for applied, as in step 3. Expected: 0
```

**KVM**

```bash
kubectl -n oran-o2 rollout restart deploy/o2api && kubectl -n oran-o2 rollout status deploy/o2api --timeout=300s   # Expected: successfully rolled out
kubectl -n oran-o2 exec deploy/o2api -c watcher -- grep pdu_interval /configs/o2app.conf   # Expected: pdu_interval = 5
```

**Active controller**

```bash
system helm-override-update ocloud-prometheus ocloud-prometheus ocloud-telemetry --reuse-values --set scrape.interval=5s --set scrape.timeout=4s   # Expected: a table with interval: 5s, timeout: 4s
system application-apply ocloud-prometheus   # wait for applied, as in step 2. Expected: a table with status applying
```

**galileo**

```bash
cp -p /root/outlets.ini.before-1s /etc/ocloud-pdu/outlets.ini && systemctl restart ocloud-pdu-collector && sleep 5 && journalctl -u ocloud-pdu-collector -n 1 --no-pager   # Expected: ... poll every 5 s ...
```

If only the PDU has errors, the galileo block alone removes the load. Then undo the other two steps before the next job.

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
