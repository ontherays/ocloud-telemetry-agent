# InfluxDB shipper

**Purpose:** install and operate the shipper on galileo that copies run files to InfluxDB.
**Status:** 2026-12-15. The tests of this version ran on the KVM, with a stand-in for InfluxDB. galileo still runs an older version until Ravi does section 4. Each block holds one command. A `# run from:` line gives the working folder. The lines after a command show the expected output, not a captured one.

The shipper stays the path to the analysis store for full run detail (TD12). ETHOS run fields come only from `/window`, never from InfluxDB.

## 1. Data path

The nodes cannot reach InfluxDB. galileo reaches both sides. The shipper pulls the run folders of each node with rsync, converts the CSV files to line protocol and writes them. The run files on the node stay the authoritative record.

Addresses are in [lab-parameters.md](lab-parameters.md). The bucket is `infra-telemetry`. Older documents named `ocloud-metrics`, which was never used in the code.

## 2. Files and behaviour

| Item | Name in the repository | Name on galileo |
|---|---|---|
| Shipper | `influxDB/influx_ship.py` | `/root/ocloud-influx-shipper/influx_ship.py` |
| Launcher | `influxDB/ship_influx.sh` | `/root/ocloud-influx-shipper/ship_influx.sh` |
| systemd unit | `influxDB/ocloud-shipper.service` | `/etc/systemd/system/ocloud-shipper.service` |
| Settings | not in the repository | `/etc/ocloud-shipper.env` |
| Mirror of the runs | - | `<MIRROR_DIR>/<node>/<run_id>/` |

| Rule | Behaviour |
|---|---|
| Closed runs only | A run is shipped when `summary.json` exists. The agent writes this file last. An open run waits. |
| Changed run | If a CSV file changes after the shipment, the run is shipped again. |
| Same points | The time of a point is the start of the run plus `t_offset_s` of the row, in nanoseconds. A second shipment overwrites the same points. |
| Mark | The file `.shipped` in the mirror folder holds the time, the number of points and the size and time of each CSV file. |
| Runs of the older shipper | Their mark holds only a time. Their points have a resolution of 1 s. The shipper leaves them out, because a second shipment would double them. |
| Several nodes | Each node has its own mirror folder and its tag `node`. A failure of one node does not stop the others. |
| Archives | `*.tar.gz` files are not pulled. If compression is on, the agent compresses a run 30 days after its end: see [run-a-measurement.md](run-a-measurement.md), section 11. |

## 3. Installation

Run all commands on galileo as root, because the service uses the SSH key of root. The host needs Python 3.9 or later, rsync and a clone of this repository.

1. Create an SSH key and copy it to each node. This example shows joule.

   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/joule_key -N ''
   # Generating public/private ed25519 key pair.
   # ...
   ```

   ```bash
   ssh-copy-id -i ~/.ssh/joule_key.pub sysadmin@<joule-address>
   # ...
   # Number of key(s) added: 1
   ```

   ```bash
   ssh -o BatchMode=yes -i ~/.ssh/joule_key sysadmin@<joule-address> 'echo ok'
   # ok
   ```

   The last command must not ask for a password.

2. Create a token in InfluxDB with write access to the bucket (Load Data, then API Tokens).

3. Create `/etc/ocloud-shipper.env` with this content. This file is the only place for the token.

   ```
   INFLUX_URL=http://<smo-address>:30138
   INFLUX_ORG=ravi-ric
   INFLUX_BUCKET=infra-telemetry
   INFLUX_TOKEN=<influx-token>
   RSYNC_RSH="ssh -o BatchMode=yes -i /root/.ssh/joule_key"
   SHIP_SOURCES="joule=sysadmin@<joule-address>:/mnt/debugging-logs/runs/ kepler=sysadmin@<kepler-address>:/mnt/debugging-logs/runs/"
   MIRROR_DIR=/root/ocloud-influx-shipper/runs-mirror
   SHIP_INTERVAL=60
   ```

   `SHIP_SOURCES` holds one entry for each node: the name, `=`, and the rsync source. Leave kepler out until its SSH key works.

   Then limit the access to root:

   ```bash
   sudo chmod 600 /etc/ocloud-shipper.env
   # (no output on success)
   ```

4. Copy the program and the launcher.

   ```bash
   # run from: ~/ocloud-telemetry-agent/influxDB
   sudo install -D -m 755 -t /root/ocloud-influx-shipper influx_ship.py ship_influx.sh
   # (no output on success)
   ```

5. Install the service.

   ```bash
   # run from: ~/ocloud-telemetry-agent/influxDB
   sudo cp ocloud-shipper.service /etc/systemd/system/ocloud-shipper.service
   # (no output on success)
   ```

   ```bash
   sudo systemctl daemon-reload
   # (no output on success)
   ```

   ```bash
   sudo systemctl enable --now ocloud-shipper
   # Created symlink <link> -> <unit file>.
   ```

   ```bash
   sudo systemctl is-active ocloud-shipper
   # active
   ```

## 4. Update from the older version

**Pending on 2026-12-15.** Ravi gave the installed setup on 2026-12-14 (verified on galileo by Ravi). galileo has no clone of this repository. The steps delete nothing and move no run folder.

| Item | Older version on galileo (Ravi, 2026-12-14) |
|---|---|
| Program | `/root/ocloud-influx-shipper/influx-ship.py`, started by the unit with `watch` |
| Settings | `/etc/ocloud-shipper.env` with `INFLUX_URL`, `INFLUX_ORG`, `INFLUX_BUCKET`, `INFLUX_TOKEN`, `RSYNC_RSH`, `SHIP_INTERVAL` |
| Defaults in use | joule run folder as the source, mirror `./runs-mirror`, node name `joule` |
| Mirror | `/root/ocloud-influx-shipper/runs-mirror/<run_id>/`, one folder for each run, without a node folder |

The new shipper reads `<MIRROR_DIR>/<node>/` (`influxDB/influx_ship.py:239`, `:270`). It refuses run folders directly in `MIRROR_DIR` (`influx_ship.py:79-83`). A new folder `mirrors` with the link `joule -> ../runs-mirror` gives the new layout. The existing mirror stays where it is. rsync runs without `--delete`, so the shipper removes no mirror folder (`influx_ship.py:241`). A rehearsal on the KVM (2026-12-15) used local folders, without SSH. The new version sent no older run again, and shipped a new run once. After the rollback, the older version shipped nothing twice.

Run the galileo commands as root. Run each line alone, and compare its output with the comment.

### 4.1 Backup

**galileo**

```bash
systemctl show -p FragmentPath ocloud-shipper   # unit file. Expected: FragmentPath=/etc/systemd/system/ocloud-shipper.service
systemctl cat ocloud-shipper | grep -E 'ExecStart|EnvironmentFile|WorkingDirectory'   # installed names. Expected:
#   EnvironmentFile=/etc/ocloud-shipper.env
#   WorkingDirectory=/root/ocloud-influx-shipper
#   ExecStart=/usr/bin/python3 /root/ocloud-influx-shipper/influx-ship.py watch
cut -d= -f1 /etc/ocloud-shipper.env   # names only, no values. Expected: the six names of the table above
ls -A /root/ocloud-influx-shipper   # shipper folder. Expected: influx-ship.py  runs-mirror (no influx_ship.py, no mirrors)
systemctl stop ocloud-shipper   # stop the older version. Runs stay on joule. Expected: no output
ls /root/ocloud-shipper-backup.tgz   # the name must be free. Expected: ls: cannot access ...: No such file or directory
(umask 077; tar -czf /root/ocloud-shipper-backup.tgz --exclude=runs-mirror /root/ocloud-influx-shipper /etc/ocloud-shipper.env /etc/systemd/system/ocloud-shipper.service)   # backup, root only, it holds the token. Expected: tar: Removing leading `/' from member names
ls -1 /root/ocloud-influx-shipper/runs-mirror > /root/ocloud-shipper-mirror-list.txt   # list of the mirror folders. Expected: no output
```

Verify the backup:

**galileo**

```bash
tar -tzf /root/ocloud-shipper-backup.tgz   # content. Expected:
#   root/ocloud-influx-shipper/
#   root/ocloud-influx-shipper/influx-ship.py
#   etc/ocloud-shipper.env
#   etc/systemd/system/ocloud-shipper.service
tar -dzf /root/ocloud-shipper-backup.tgz -C /   # compare with the files on disk. Expected: no output
stat -c '%a %U' /root/ocloud-shipper-backup.tgz   # access. Expected: 600 root
wc -l < /root/ocloud-shipper-mirror-list.txt   # mirror folders. Expected: 2544
```

Stop here if one output differs. Start the older version again with `systemctl start ocloud-shipper`.

### 4.2 Required mark check

The new shipper sends every closed run without a `.shipped` mark. A closed run has `summary.json`. Do this check before the first pass.

**galileo**

```bash
cd /root/ocloud-influx-shipper/runs-mirror   # the existing mirror. Expected: no output
find . -mindepth 1 -maxdepth 1 -type d | wc -l   # run folders. Expected: 2544
find . -mindepth 2 -maxdepth 2 -name .shipped | wc -l   # marks. Expected: 2544
for d in */; do [ -e "$d/summary.json" ] && [ ! -e "$d/.shipped" ] && echo "$d"; done | wc -l   # closed runs without a mark. Expected: 0
```

If the last number is not 0, STOP. Do not start the new shipper. Start the older version again with `systemctl start ocloud-shipper`, and tell Ravi.

Result on 2026-12-15 (verified on galileo by Ravi): 2544 run folders, 2544 marks, 0 closed runs without a mark. All 123 joule runs are in the mirror.

### 4.3 New files

**galileo**

```bash
mkdir /root/ocloud-shipper-new   # new folder for the copy. Expected: no output
```

**KVM**

```bash
cd ~/ocloud-telemetry-agent && git branch --show-current   # clone on main after the merge. Expected: main
sha256sum influxDB/influx_ship.py influxDB/ship_influx.sh influxDB/ocloud-shipper.service   # sums for the check on galileo. Expected: three lines
scp influxDB/influx_ship.py influxDB/ship_influx.sh influxDB/ocloud-shipper.service root@<galileo-address>:/root/ocloud-shipper-new/   # copy. Expected: one line for each file, after the password
```

The galileo address is in [lab-parameters.md](lab-parameters.md).

### 4.4 Installation beside the older program

**galileo**

```bash
cd /root/ocloud-shipper-new && sha256sum influx_ship.py ship_influx.sh ocloud-shipper.service   # copy check. Expected: the three sums of the KVM
install -m 755 -t /root/ocloud-influx-shipper influx_ship.py ship_influx.sh   # new program beside influx-ship.py. Expected: no output
mkdir /root/ocloud-influx-shipper/mirrors   # folder for the node mirrors. Expected: no output
ln -s ../runs-mirror /root/ocloud-influx-shipper/mirrors/joule   # joule uses the existing mirror. Expected: no output
ls /root/ocloud-influx-shipper/mirrors/joule/ | wc -l   # link check. Expected: 2544, as in the mirror list
install -m 644 ocloud-shipper.service /etc/systemd/system/ocloud-shipper.service   # new unit, the old one is in the backup. Expected: no output
systemctl daemon-reload   # read the new unit. Expected: no output
systemctl cat ocloud-shipper | grep ExecStart   # new program. Expected: ExecStart=/usr/bin/python3 /root/ocloud-influx-shipper/influx_ship.py watch
printf '%s\n' 'SHIP_SOURCES="joule=sysadmin@<joule-address>:/mnt/debugging-logs/runs/"' 'MIRROR_DIR=/root/ocloud-influx-shipper/mirrors' >> /etc/ocloud-shipper.env   # add the two new names. Expected: no output
cut -d= -f1 /etc/ocloud-shipper.env   # names only. Expected: the six names, then SHIP_SOURCES and MIRROR_DIR
```

Replace `<joule-address>` with the joule address of [lab-parameters.md](lab-parameters.md). The other settings stay as they are. kepler stays out until section 4.6.

### 4.5 Check

**galileo**

```bash
bash /root/ocloud-influx-shipper/ship_influx.sh once   # one manual pass. Expected: no output, or one line for each run that ended after the stop:
#   [<time>] shipped <run_id> from joule (<n> points) -> infra-telemetry
systemctl start ocloud-shipper   # start the new version. Expected: no output
systemctl is-active ocloud-shipper   # state. Expected: active
journalctl -u ocloud-shipper -f   # log, Ctrl-C to end. Expected, after the next closed run on joule:
#   [<time>] watch mode, every <SHIP_INTERVAL>s, sources: joule
#   [<time>] shipped <run_id> from joule (<n> points) -> infra-telemetry
```

A short run on joule gives the `shipped` line: see [run-a-measurement.md](run-a-measurement.md), section 6. Do the rollback if a line shows `ERROR`, `rsync failed` or `FAILED`.

### 4.6 kepler

kepler does not accept `/root/.ssh/joule_key` from galileo (Ravi, 2026-12-15). Do this step only after Ravi decides the key: see the tracker. `<kepler-key>` is that key.

**galileo**

```bash
ssh -o BatchMode=yes -i <kepler-key> sysadmin@<kepler-address> 'echo ok'   # key check. Expected: ok
cp -p /etc/ocloud-shipper.env /root/ocloud-shipper-env-before-kepler   # backup, mode 600 is kept. Expected: no output
```

Then add `kepler=sysadmin@<kepler-address>:/mnt/debugging-logs/runs/` to the `SHIP_SOURCES` line. A second key also needs a change of `RSYNC_RSH`, because it names one key. Restart the service. kepler gets its own folder `mirrors/kepler`.

### 4.7 Rollback

The rollback restores the older unit and settings. The new files and the link stay, and they have no effect on the older program.

**galileo**

```bash
systemctl stop ocloud-shipper   # stop the new version. Expected: no output
tar -xzf /root/ocloud-shipper-backup.tgz -C / etc/ocloud-shipper.env etc/systemd/system/ocloud-shipper.service   # older settings and unit. Expected: no output
systemctl daemon-reload   # read the older unit. Expected: no output
systemctl cat ocloud-shipper | grep ExecStart   # older program. Expected: ExecStart=/usr/bin/python3 /root/ocloud-influx-shipper/influx-ship.py watch
cut -d= -f1 /etc/ocloud-shipper.env   # names only. Expected: the six names, without SHIP_SOURCES and MIRROR_DIR
systemctl start ocloud-shipper   # start the older version. Expected: no output
journalctl -u ocloud-shipper -n 5 --no-pager   # log. Expected:
#   [<time>] watch mode, every <SHIP_INTERVAL>s
#   [<time>] nothing new to ship
```

The older version reads every `.shipped` mark as "shipped", also the new ones, so it ships no run twice. The expected log lines come from the older code in this repository (commit `74dd246`, `influxDB/influx.py:246`, `:259`). That galileo runs the same code is an assumption: `grep -n 'nothing new to ship' /root/ocloud-influx-shipper/influx-ship.py` on galileo settles it.

## 5. Operation

Run all commands on galileo.

Show the state:

```bash
sudo systemctl status ocloud-shipper
# ocloud-shipper.service - O-Cloud telemetry InfluxDB shipper
#      Loaded: loaded (<unit file>; enabled; ...)
#      Active: active (running) since <date>; <time> ago
# ...
```

Follow the log, and press Ctrl-C to stop:

```bash
journalctl -u ocloud-shipper -f
# <date> <host> <unit>[<pid>]: [<time>] shipped <run_id> from <node> (<n> points) -> infra-telemetry
```

Show the last log lines:

```bash
journalctl -u ocloud-shipper -e
# <date> <host> <unit>[<pid>]: <log line>
```

Restart after a change of the settings:

```bash
sudo systemctl restart ocloud-shipper
# (no output on success)
```

Stop:

```bash
sudo systemctl stop ocloud-shipper
# (no output on success)
```

Start:

```bash
sudo systemctl start ocloud-shipper
# (no output on success)
```

Turn off the start after a reboot:

```bash
sudo systemctl disable ocloud-shipper
# Removed <link>.
```

Ship new runs once by hand:

```bash
bash /root/ocloud-influx-shipper/ship_influx.sh once
# [<time>] shipped <run_id> from <node> (<n> points) -> infra-telemetry
```

Ship all runs of this version again from the mirror. Stop the service first:

```bash
bash /root/ocloud-influx-shipper/ship_influx.sh reship
# [<time>] shipped <run_id> from <node> (<n> points) -> infra-telemetry
# [<time>] joule: left out <n> run(s) of the older shipper
```

Ship one run again, also a run of the older version:

```bash
bash /root/ocloud-influx-shipper/ship_influx.sh reship <run_id>
# [<time>] shipped <run_id> from <node> (<n> points) -> infra-telemetry
```

**Warning:** the points of a run of the older version have other times. If you ship it again, InfluxDB holds both sets. Delete the old points of that `run_id` first.

The service starts by itself after a reboot of galileo. It restarts after a failure.

## 6. Data in InfluxDB

Every point has the tags `run_id`, `node` and `condition`. `condition` is the condition ID of the telemetry contract. The shipper maps the older labels: see [telemetry-contract.md](../2-interfaces/telemetry-contract.md), section 5.1. Points of the older shipper keep their first letter (`A` to `D`), or the ID for ETHOS runs.

| Measurement | Extra tags | Fields |
|---|---|---|
| `ocloud_power` | `domain`, `name`, `socket` | `watts`, `joules` |
| `ocloud_cpu` | `cpu`, `isolated` | `ps_busy_pct`, `idle_busy_pct` (stale values are left out) |
| `ocloud_perf` | - | `ipc`, `mpki`, `instructions`, `cache_misses`, `context_switches` |
| `ocloud_freq` | - | `delivered_ratio`, `aperf`, `mperf` |
| `ocloud_cstate` | - | `c1_residency`, `c6_residency` |
| `ocloud_membw` | `socket` | `read_mib`, `write_mib`, `total_mib` |
| `ocloud_thermal` | `zone`, `type` | `temp_c` |

Roles, threads and Redfish data are not shipped (TB27). OAI runs have no perf, frequency, C-state or memory data.

## 7. Reading the data

- **InfluxDB UI.** Set the time range to the capture dates. Points have the capture time, not the shipping time.
- **Grafana.** Add an InfluxDB data source with the URL, the organisation, the bucket and a token with read access. Use `ocloud_power`, field `watts`, `name=package-1`, grouped by `condition`.
- **ETHOS.** It can read the same bucket with the tags `run_id` and `condition`.

## 8. Troubleshooting

| Symptom | Cause and action |
|---|---|
| `missing env` | The settings are not loaded. Use the service or the launcher. |
| `SHIP_SOURCES is not set`, or `run folders directly in ...` | The settings or the mirror are from the older version. Do section 4. |
| `<node>: rsync failed` | The message gives the reason. The shipper ships no run of this node until the error is gone. A `gnb-config.yml` that the SSH user cannot read also causes it (TB37). |
| `<n> run(s) without summary.json wait` | A run is active, or it was interrupted and never got its summary. The shipper does not send it. |
| rsync asks for a password | The SSH key is missing. Do step 1 of section 3 again. |
| A run in InfluxDB has too few samples | The older shipper sent it before it ended, or samples shared one second. Ship this run again: see section 5. |
| `No tag keys found` in the UI | The time range is too short. |

## 9. References

- `influxDB/`. Tests: `tests/test_shipper.py`. Decision TD12 in [design.md](../1-overview/design.md).
