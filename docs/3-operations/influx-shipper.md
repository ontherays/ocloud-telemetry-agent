# InfluxDB shipper

**Purpose:** install and operate the shipper on galileo that copies run files to InfluxDB.
**Status:** 2026-12-15. galileo runs this version, `f345716`, since 2026-12-15, with the sources joule and kepler (Ravi, sections 4.9 and 4.10). The tests ran on the KVM, with a stand-in for InfluxDB. Each block names its host. Every command has its expected output in a comment.

The shipper stays the path to the analysis store for full run detail (TD12). ETHOS run fields come only from `/window`, never from InfluxDB.

## 0. Variables

Run this block first, in every new shell, on the KVM and on galileo. The values come from [lab-parameters.md](lab-parameters.md).

**KVM and galileo**

```bash
GALILEO=192.168.8.35; JOULE=192.168.206.82; KEPLER=192.168.206.238; SMO=192.168.8.69   # lab addresses. Expected: no output
```

A command that needs a variable stops with `run the variables block first` if the variable is not set. It then changes nothing.

## 1. Data path

The nodes cannot reach InfluxDB. galileo reaches both sides. The shipper pulls the run folders of each node with rsync, converts the CSV files to line protocol and writes them. The run files on the node stay the authoritative record.

The bucket is `infra-telemetry`. Older documents named `ocloud-metrics`, which was never used in the code.

## 2. Files and behaviour

| Item | Name in the repository | Name on galileo |
|---|---|---|
| Shipper | `influxDB/influx_ship.py` | `/root/ocloud-influx-shipper/influx_ship.py` |
| Launcher for manual runs | `influxDB/ship_influx.sh` | `/root/ocloud-influx-shipper/ship_influx.sh` |
| systemd unit | `influxDB/ocloud-shipper.service` | `/etc/systemd/system/ocloud-shipper.service` |
| Settings | not in the repository | `/etc/ocloud-shipper.env` |
| Mirror of the runs | - | `MIRROR_DIR/NODE/RUN_ID/` |

| Rule | Behaviour |
|---|---|
| Closed runs only | A run is shipped when `summary.json` exists. The agent writes this file last. An open run waits. |
| Changed run | If a CSV file changes after the shipment, the run is shipped again. |
| Same points | The time of a point is the start of the run plus `t_offset_s` of the row, in nanoseconds. A second shipment overwrites the same points. |
| Mark | The file `.shipped` in the mirror folder holds the time, the number of points and the size and time of each CSV file. |
| Runs of the older shipper | Their mark holds only a time. Their points have a resolution of 1 s. The shipper leaves them out, because a second shipment would double them (`influxDB/influx_ship.py:204-214`). |
| Several nodes | Each node has its own mirror folder and its tag `node`. A failure of one node does not stop the others. |
| ETHOS IDs | `meta.run_id` and `meta.job_id` of the manifest become the tags `ethos_run_id` and `job_id` (TD63). A run without them gets no such tag. |
| Tables | `power.csv`, `thermal.csv` and the detailed tables when present. `cores.csv` only for a run with `meta.ship_cpu` set to `true`, which Ravi chooses for each run. The default is off: see [run-a-measurement.md](run-a-measurement.md), section 6.1. Never `threads.csv`, `roles.csv`, `cpufreq.csv` or `redfish.csv` (TD64). |
| Files that are not pulled | `*.tar.gz`, `*.part` and `gnb-config.yml`. Older runs hold copies of `gnb-config.yml` that the SSH user cannot read (TB37). Any other rsync error stops the node, so no part of a run is shipped. |
| Archives | If compression is on, the agent compresses a run 30 days after its end: see [run-a-measurement.md](run-a-measurement.md), section 11. |
| Manual runs | `ship_influx.sh` starts the shipper with `systemd-run`, so systemd reads the settings file as for the service. Do not load the file with `set -a; . FILE`: bash runs an unquoted value such as `RSYNC_RSH=ssh -o ...` as a command. The launcher needs systemd 236 or later. |

## 3. Installation

This section is for a new host. Run the galileo commands as root. The service uses the SSH key of root. galileo needs Python 3.9 or later, rsync and systemd 236 or later. It has no clone of this repository, so the files come from the KVM.

**galileo**

```bash
systemctl --version | head -1   # Expected: systemd N, with N 236 or more
ssh-keygen -t ed25519 -f /root/.ssh/joule_key -N ''   # key for the nodes. Expected: Generating public/private ed25519 key pair. ...
ssh-copy-id -i /root/.ssh/joule_key.pub sysadmin@"${JOULE:?run the variables block first}"   # Expected: Number of key(s) added: 1, after the password
```

**galileo**

```bash
ssh -o BatchMode=yes -i /root/.ssh/joule_key sysadmin@"${JOULE:?run the variables block first}" 'echo ok'   # no password prompt. Expected: ok
mkdir /root/ocloud-influx-shipper   # program folder. Expected: no output
```

**KVM**

```bash
cd ~/ocloud-telemetry-agent && git branch --show-current   # clone on main. Expected: main
scp influxDB/influx_ship.py influxDB/ship_influx.sh influxDB/ocloud-shipper.service root@"${GALILEO:?run the variables block first}":/root/ocloud-influx-shipper/   # Expected: one line for each file, after the password
```

Create a token in InfluxDB with write access to the bucket (Load Data, then API Tokens). Then enter it on galileo. The input is not shown:

**galileo**

```bash
read -rs -p "InfluxDB token: " INFLUX_TOKEN; echo   # Expected: InfluxDB token: (type it and press Enter)
```

**galileo** (the same shell)

```bash
(umask 077; printf '%s\n' "INFLUX_URL=http://${SMO:?run the variables block first}:30138" INFLUX_ORG=ravi-ric INFLUX_BUCKET=infra-telemetry "INFLUX_TOKEN=${INFLUX_TOKEN:?no token}" 'RSYNC_RSH="ssh -o BatchMode=yes -i /root/.ssh/joule_key"' "SHIP_SOURCES=\"joule=sysadmin@${JOULE:?run the variables block first}:/mnt/debugging-logs/runs/\"" MIRROR_DIR=/root/ocloud-influx-shipper/mirrors SHIP_INTERVAL=60 > /etc/ocloud-shipper.env); unset INFLUX_TOKEN   # settings, mode 600. Expected: no output
cut -d= -f1 /etc/ocloud-shipper.env   # names only, no values. Expected: INFLUX_URL INFLUX_ORG INFLUX_BUCKET INFLUX_TOKEN RSYNC_RSH SHIP_SOURCES MIRROR_DIR SHIP_INTERVAL, one per line
cd /root/ocloud-influx-shipper && chmod 755 influx_ship.py ship_influx.sh && mv ocloud-shipper.service /etc/systemd/system/   # Expected: no output
systemctl daemon-reload && systemctl enable --now ocloud-shipper   # Expected: Created symlink ... ocloud-shipper.service.
systemctl is-active ocloud-shipper   # Expected: active
```

`SHIP_SOURCES` holds one entry for each node: the name, `=`, and the rsync source. Leave kepler out until its SSH key works.

## 4. Reinstall from the current state

**Done on 2026-12-15** by Ravi: result in section 4.9. This section starts from the state of galileo after the two attempts of 2026-12-15 (tracker, section 2.1). The steps delete nothing and move no run folder.

| Item | State on galileo before the reinstall (Ravi, 2026-12-15) |
|---|---|
| Service | Older program `/root/ocloud-influx-shipper/influx-ship.py watch`, with the original unit and settings (6 names) |
| Backup | `/root/ocloud-shipper-backup.tgz`: the original settings, the unit and `influx-ship.py` |
| Mirror | `/root/ocloud-influx-shipper/runs-mirror/RUN_ID/`, every run with a mark of the older shipper, and one stray top-level `.shipped` (it stays: the shipper reads only folders) |
| Link | `/root/ocloud-influx-shipper/mirrors/joule -> ../runs-mirror` |
| Copies of an earlier version | `influx_ship.py` and `ship_influx.sh` beside the older program, unused. `/root/ocloud-shipper-new/` holds the 3 files and `SHA256SUMS`. |
| Quarantine | `/root/ocloud-shipper-quarantine-20261215/`: 123 run copies. It stays until the check of the points in the tracker passes. |

Only `influx_ship.py` and `ship_influx.sh` changed. The unit file in `/root/ocloud-shipper-new/` is still current.

| File | sha256 on `main` after the merge of `ethos-ids-and-config-archive-removal` |
|---|---|
| `influx_ship.py` | `02d13fd9c98a49a730c90e0d34bb201ee3833bc5cbad6d8e90f98d82c0a2be81` |
| `ship_influx.sh` | `238156da95a8646fbb34829fc0a0b83c3db2cb1f01a21c52c9fa21e1686db543` |

The `once` pass and the live proof in sections 4.5 and 4.6 ship no CPU rows, because those runs have no `meta.ship_cpu`. Run the galileo commands as root, after the variables block of section 0.

### 4.1 Check of the state

**galileo**

```bash
systemctl --version | head -1   # the launcher needs 236. Expected: systemd N, with N 236 or more
systemctl cat ocloud-shipper | grep ExecStart   # older program. Expected: ExecStart=/usr/bin/python3 /root/ocloud-influx-shipper/influx-ship.py watch
cut -d= -f1 /etc/ocloud-shipper.env   # names only. Expected: INFLUX_URL INFLUX_ORG INFLUX_BUCKET INFLUX_TOKEN RSYNC_RSH SHIP_INTERVAL, one per line
tar -dzf /root/ocloud-shipper-backup.tgz -C / etc/ocloud-shipper.env etc/systemd/system/ocloud-shipper.service root/ocloud-influx-shipper/influx-ship.py   # backup equals the files in use. Expected: no output
ls -A /root/ocloud-influx-shipper/mirrors   # only the link. Expected: joule
readlink /root/ocloud-influx-shipper/mirrors/joule   # Expected: ../runs-mirror
ls /root/ocloud-shipper-quarantine-20261215 | wc -l   # kept copies. Expected: 123
cd /root/ocloud-shipper-new && sha256sum -c SHA256SUMS   # earlier copy. Expected: three lines that end with OK
mkdir /root/ocloud-shipper-fix   # new folder for the changed files. Expected: no output
```

Stop if one output differs.

### 4.2 Changed files

**KVM**

```bash
cd ~/ocloud-telemetry-agent && git branch --show-current   # clone on main after the merge. Expected: main
sha256sum influxDB/influx_ship.py influxDB/ship_influx.sh | tee /tmp/SHA256SUMS   # sums for the check on galileo. Expected: the two sums in the table below
scp influxDB/influx_ship.py influxDB/ship_influx.sh /tmp/SHA256SUMS root@"${GALILEO:?run the variables block first}":/root/ocloud-shipper-fix/   # Expected: one line for each file, after the password
```

**galileo**

```bash
cd /root/ocloud-shipper-fix && sed -i 's#influxDB/##' SHA256SUMS && sha256sum -c SHA256SUMS   # copy check. Expected: influx_ship.py: OK and ship_influx.sh: OK
```

### 4.3 Required mark check

The new shipper sends every closed run without a `.shipped` mark. A closed run has `summary.json`.

**galileo**

```bash
systemctl stop ocloud-shipper   # stop the older program. Runs stay on joule. Expected: no output
cd /root/ocloud-influx-shipper/runs-mirror && for d in */; do [ -e "$d/summary.json" ] && [ ! -e "$d/.shipped" ] && echo "$d"; done | wc -l   # closed runs without a mark. Expected: 0
```

If the number is not 0, STOP. Start the older program again with `systemctl start ocloud-shipper`, and tell Ravi.

### 4.4 Installation

**galileo**

```bash
cd /root/ocloud-shipper-fix && install -m 755 -t /root/ocloud-influx-shipper influx_ship.py ship_influx.sh   # replaces the unused copies. Expected: no output
install -m 644 /root/ocloud-shipper-new/ocloud-shipper.service /etc/systemd/system/ocloud-shipper.service   # new unit, the old one is in the backup. Expected: no output
systemctl daemon-reload   # Expected: no output
systemctl cat ocloud-shipper | grep ExecStart   # Expected: ExecStart=/usr/bin/python3 /root/ocloud-influx-shipper/influx_ship.py watch
printf '%s\n' "SHIP_SOURCES=\"joule=sysadmin@${JOULE:?run the variables block first}:/mnt/debugging-logs/runs/\"" MIRROR_DIR=/root/ocloud-influx-shipper/mirrors >> /etc/ocloud-shipper.env   # the two new names. Expected: no output
grep -E '^(SHIP_SOURCES|MIRROR_DIR)=' /etc/ocloud-shipper.env   # Expected: SHIP_SOURCES="joule=sysadmin@192.168.206.82:/mnt/debugging-logs/runs/" and MIRROR_DIR=/root/ocloud-influx-shipper/mirrors
```

Never start the older program with these settings: it reads `MIRROR_DIR` and pulls every run again. The rollback restores the settings first.

### 4.5 Manual passes

**galileo**

```bash
bash /root/ocloud-influx-shipper/ship_influx.sh local   # mirror only, no pull. Expected: no output, or "joule: N run(s) without summary.json wait"
bash /root/ocloud-influx-shipper/ship_influx.sh once   # pull and ship. Expected: no "rsync failed" and no "shipped" line
```

A `shipped` line in the `once` pass is a run that ended on joule after the stop. Do the rollback if a line shows `ERROR`, `rsync failed` or `FAILED`.

### 4.6 Start and live proof

**galileo**

```bash
systemctl start ocloud-shipper && systemctl is-active ocloud-shipper   # new version. Expected: active
journalctl -u ocloud-shipper -n 3 --no-pager   # Expected: ... watch mode, every Ns, sources: joule
```

Make a short light run on joule from the KVM. First check that no ETHOS job and no run is active:

**KVM**

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # ETHOS job lock. Expected: {"held":false,...}. If true, wait.
curl -s -m 5 http://"${JOULE:?run the variables block first}":5010/experiment/status | head -c 40   # Expected: {"active": false, ...
curl -s -m 10 -X POST -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" -d '{"label": "shipper-check"}' http://"$JOULE":5010/experiment/start | head -c 80   # Expected: {"run_id": "2026...-shipper-check-...", ...
sleep 30; curl -s -m 10 -X POST -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://"$JOULE":5010/experiment/stop | head -c 80   # 30 s run. Expected: {... "completeness": {"ok": true, ...
```

**galileo**

```bash
journalctl -u ocloud-shipper -f   # Ctrl-C to end. Expected, within one minute: ... shipped 2026...-shipper-check-... from joule (N points) -> infra-telemetry
```

### 4.7 kepler

**Done on 2026-12-15** by Ravi: result in section 4.10. One key serves both nodes. Its file name `/root/.ssh/joule_key` says joule, but it is the shipper key of galileo. `RSYNC_RSH` therefore does not change.

**galileo**

```bash
ssh-copy-id -i /root/.ssh/joule_key.pub sysadmin@"${KEPLER:?run the variables block first}"   # key to kepler. Expected: Number of key(s) added: 1
ssh -o BatchMode=yes -i /root/.ssh/joule_key sysadmin@"$KEPLER" 'echo ok'   # key check. Expected: ok
cp -p /etc/ocloud-shipper.env /etc/ocloud-shipper.env.bak-20261215-kepler   # backup, mode 600 is kept. Expected: no output
```

Then add `kepler=sysadmin@192.168.206.238:/mnt/debugging-logs/runs/` to the `SHIP_SOURCES` line, and restart the service. kepler gets its own folder `mirrors/kepler`.

### 4.8 Rollback

Restore the settings before the older program starts.

**galileo**

```bash
systemctl stop ocloud-shipper   # Expected: no output
tar -xzf /root/ocloud-shipper-backup.tgz -C / etc/ocloud-shipper.env etc/systemd/system/ocloud-shipper.service   # original settings and unit. Expected: no output
systemctl daemon-reload   # Expected: no output
cut -d= -f1 /etc/ocloud-shipper.env   # Expected: the six names of section 4.1, without SHIP_SOURCES and MIRROR_DIR
systemctl cat ocloud-shipper | grep ExecStart   # Expected: ExecStart=/usr/bin/python3 /root/ocloud-influx-shipper/influx-ship.py watch
systemctl start ocloud-shipper   # Expected: no output
journalctl -u ocloud-shipper -n 3 --no-pager   # Expected: ... watch mode, every Ns and ... nothing new to ship
```

The new files, the link and the quarantine folder stay. The older program reads every `.shipped` mark as "shipped", so it ships no run twice.

### 4.9 Result

| Check (Ravi, 2026-12-15) | Result |
|---|---|
| galileo | systemd 252 |
| Files | `influx_ship.py` and `ship_influx.sh` from `/root/ocloud-shipper-fix`, sums OK. The unit file from `/root/ocloud-shipper-new`. |
| Settings | Now with `SHIP_SOURCES` (joule only) and `MIRROR_DIR=/root/ocloud-influx-shipper/mirrors` |
| Manual passes | `local` and `once` shipped nothing. The pull was clean. |
| Service log | `watch mode, every 60s, sources: joule` |
| Live proof | Run `20261215T050117Z-tag-check-b19a75`, with `meta.run_id` `tagcheck-ethos-run-20261215` and `meta.job_id` `j-tagcheck-20261215`. In `infra-telemetry`: `ocloud_power` 152 values, `ocloud_thermal` 57 values, no `ocloud_cpu`. |
| Rollback | The older program `influx-ship.py` stays on galileo, unused, with `/root/ocloud-shipper-backup.tgz` (section 4.8) |

### 4.10 Result for kepler

| Check (Ravi, 2026-12-15) | Result |
|---|---|
| Run folder on kepler | `/mnt/debugging-logs/runs`, the same `hostPath` as on joule. `sysadmin` can read it, and no file is unreadable. |
| Key | `/root/.ssh/joule_key.pub` of galileo added to `authorized_keys` of `sysadmin` on kepler with `ssh-copy-id`. The file now has 2 lines, mode 600. Backup on kepler: `~/.ssh/authorized_keys.bak-20261215`. |
| Settings | `SHIP_SOURCES="joule=sysadmin@192.168.206.82:/mnt/debugging-logs/runs/ kepler=sysadmin@192.168.206.238:/mnt/debugging-logs/runs/"`. Backup: `/etc/ocloud-shipper.env.bak-20261215-kepler`. |
| Service log | `watch mode, every 60s, sources: joule, kepler`, then `shipped 20261215T032007Z-kepler-smoke-5ed4e2 from kepler (203 points) -> infra-telemetry` |
| InfluxDB (`node=kepler`, 90 days) | `ocloud_power` 232 values, `ocloud_thermal` 87 values, no `ocloud_cpu`. The 232 power values are 116 points with 2 fields each. 116 power points and 87 thermal points give 203 points, as in the log. |

## 5. Operation

Run all commands on galileo as root.

**galileo**

```bash
systemctl status ocloud-shipper --no-pager | head -3   # state. Expected: ... Active: active (running) since ...
journalctl -u ocloud-shipper -f   # follow the log, Ctrl-C to end. Expected: ... shipped RUN_ID from NODE (N points) -> infra-telemetry
journalctl -u ocloud-shipper -e   # last log lines. Expected: the newest lines of the log
systemctl restart ocloud-shipper   # after a change of the settings. Expected: no output
systemctl stop ocloud-shipper   # Expected: no output
systemctl start ocloud-shipper   # Expected: no output
systemctl disable ocloud-shipper   # no start after a reboot. Expected: Removed ...
```

Manual runs use the launcher, which reads the settings as the service does:

**galileo**

```bash
bash /root/ocloud-influx-shipper/ship_influx.sh once   # ship new runs once. Expected: ... shipped RUN_ID from NODE (N points) -> infra-telemetry, or no output
bash /root/ocloud-influx-shipper/ship_influx.sh reship   # all runs of this version again. Stop the service first. Expected: shipped lines, then ... joule: left out N run(s) of the older shipper
RUN_ID=20260827T104134Z-D-ocudu-iperf-100M-fbf56c   # the run to ship again (example). Expected: no output
bash /root/ocloud-influx-shipper/ship_influx.sh reship "$RUN_ID"   # one run, also a run of the older version. Expected: ... shipped RUN_ID from joule (N points) -> infra-telemetry
```

**Warning:** the points of a run of the older version have other times. If you ship it again, InfluxDB holds both sets. Delete the old points of that `run_id` first.

The service starts by itself after a reboot of galileo. It restarts after a failure.

## 6. Data in InfluxDB

Every point has the tags `run_id` (the agent run ID), `node` and `condition`. A point of an ETHOS run also has `ethos_run_id` and `job_id` (TD63). `condition` is the condition ID of the telemetry contract. The shipper maps the older labels: see [telemetry-contract.md](../2-interfaces/telemetry-contract.md), section 5.1. Points of the older shipper keep their first letter (`A` to `D`), or the ID for ETHOS runs.

| Measurement | Extra tags | Fields |
|---|---|---|
| `ocloud_power` | `domain`, `name`, `socket` | `watts`, `joules` |
| `ocloud_cpu` | `cpu`, `isolated` | `ps_busy_pct`, `idle_busy_pct` (stale values are left out). Only for a run with `meta.ship_cpu` true. |
| `ocloud_perf` | - | `ipc`, `mpki`, `instructions`, `cache_misses`, `context_switches` |
| `ocloud_freq` | - | `delivered_ratio`, `aperf`, `mperf` |
| `ocloud_cstate` | - | `c1_residency`, `c6_residency` |
| `ocloud_membw` | `socket` | `read_mib`, `write_mib`, `total_mib` |
| `ocloud_thermal` | `zone`, `type` | `temp_c` |

Roles, threads, cpufreq and Redfish data are not shipped (TB27, TD64). OAI runs have no perf, frequency, C-state or memory data.

## 7. Reading the data

- **InfluxDB UI.** Set the time range to the capture dates. Points have the capture time, not the shipping time.
- **Grafana.** Add an InfluxDB data source with the URL, the organisation, the bucket and a token with read access. Use `ocloud_power`, field `watts`, `name=package-1`, grouped by `condition`.
- **ETHOS.** It reads `ocloud_power` by the tag `run_id` today. A person finds the points of an ETHOS run by the tag `ethos_run_id`, or of a job by `job_id`.

## 8. Troubleshooting

| Symptom | Cause and action |
|---|---|
| `missing env` | The settings are not loaded. Use the service or the launcher. |
| `SHIP_SOURCES is not set`, or `run folders directly in ...` | The settings or the mirror are from the older version. Do section 4. |
| `-o: command not found` in a manual run | The settings file was loaded with bash. Use `ship_influx.sh`: see section 2. |
| `NODE: rsync failed` | The message gives the reason. The shipper ships no run of this node until the error is gone. `gnb-config.yml` is not pulled, so it causes no error (TB37). |
| `N run(s) without summary.json wait` | A run is active, or it was interrupted and never got its summary. The shipper does not send it. |
| rsync asks for a password | The SSH key is missing. Do the key steps of section 3 again. |
| A run in InfluxDB has too few samples | The older shipper sent it before it ended, or samples shared one second. Ship this run again: see section 5. |
| `No tag keys found` in the UI | The time range is too short. |

## 9. References

- `influxDB/`. Tests: `tests/test_shipper.py`. Decision TD12 in [design.md](../1-overview/design.md).
