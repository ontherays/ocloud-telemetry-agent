# InfluxDB shipper

**Purpose:** install and operate the shipper on galileo that copies run files to InfluxDB.
**Status:** 2026-12-14. The tests of this version ran on the KVM, with a stand-in for InfluxDB. galileo still runs an older version until Ravi does section 4. Each block holds one command. A `# run from:` line gives the working folder. The lines after a command show the expected output, not a captured one.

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

   `SHIP_SOURCES` holds one entry for each node: the name, `=`, and the rsync source. Leave kepler out until its SSH key works. The user name on kepler is assumed.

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

**Pending on 2026-12-14.** Run all commands on galileo as root, in this order, except where a block names the KVM. The steps change only the files of the shipper. They delete nothing.

First, get the three new files. Look for a clone of this repository:

**galileo**

```bash
ls -d /root/ocloud-telemetry-agent /root/ravi-ocloud-telemetry-agent /home/*/ocloud-telemetry-agent /home/*/ravi-ocloud-telemetry-agent 2>/dev/null
# <clone>, or no output
```

**Case A: a clone exists.** Update it and set `SRC`:

**galileo**

```bash
git -C <clone> pull --ff-only && SRC=<clone>/influxDB && ls $SRC
# influx_ship.py  ocloud-shipper.service  ship_influx.sh
```

**Case B: no clone.** Copy the files from the KVM, then set `SRC` on galileo:

**KVM**

```bash
# run from: ~/ocloud-telemetry-agent, on main after the merge
ssh root@<galileo-address> mkdir -p /root/ocloud-shipper-new && scp influxDB/influx_ship.py influxDB/ship_influx.sh influxDB/ocloud-shipper.service root@<galileo-address>:/root/ocloud-shipper-new/
# three files copied
```

**galileo**

```bash
SRC=/root/ocloud-shipper-new && ls $SRC
# influx_ship.py  ocloud-shipper.service  ship_influx.sh
```

Then do these steps in the same shell on galileo:

1. Show the installed unit. It names the program, the settings file and the working folder. Stop here if they differ from section 2, because the next steps use these names.

   ```bash
   systemctl cat ocloud-shipper | grep -E 'ExecStart|EnvironmentFile|WorkingDirectory'
   # EnvironmentFile=/etc/ocloud-shipper.env
   # WorkingDirectory=/root/ocloud-influx-shipper
   # ExecStart=/usr/bin/python3 /root/ocloud-influx-shipper/influx-ship.py watch
   ```

2. Show the names of the settings. The command does not show the values. Stop here if `MIRROR_DIR` is missing, because the mirror is then in another folder.

   ```bash
   cut -d= -f1 /etc/ocloud-shipper.env
   # INFLUX_URL ... INFLUX_TOKEN ... JOULE_RUNS MIRROR_DIR ...
   ```

3. Stop the service. Runs stay on the node and are shipped later.

   ```bash
   systemctl stop ocloud-shipper
   # (no output on success)
   ```

4. Save the installed files. The archive holds the token, so only root can read it.

   ```bash
   (umask 077; tar -czf /root/ocloud-shipper-backup.tgz --exclude=runs-mirror /root/ocloud-influx-shipper /etc/ocloud-shipper.env /etc/systemd/system/ocloud-shipper.service); tar -tzf /root/ocloud-shipper-backup.tgz
   # tar: Removing leading `/' from member names
   # root/ocloud-influx-shipper/influx-ship.py
   # ... etc/ocloud-shipper.env
   # ... etc/systemd/system/ocloud-shipper.service
   ```

5. Move the mirrored joule runs into their own folder. Their marks move with them, so no old run is shipped again.

   ```bash
   cd /root/ocloud-influx-shipper/runs-mirror && mkdir -p joule && find . -maxdepth 1 -type d -name '20*T*Z-*' -exec mv -t joule {} + && ls joule | wc -l
   # <number of runs>
   ```

6. Install the new files. The old program stays in the folder for the rollback.

   ```bash
   cd "$SRC" && install -m 755 -t /root/ocloud-influx-shipper influx_ship.py ship_influx.sh && install -m 644 ocloud-shipper.service /etc/systemd/system/ && systemctl daemon-reload
   # (no output on success)
   ```

7. Edit `/etc/ocloud-shipper.env`: replace the lines `JOULE_RUNS` and `NODE_NAME` by the line `SHIP_SOURCES` of section 3. Then check the name:

   ```bash
   grep -c '^SHIP_SOURCES=' /etc/ocloud-shipper.env
   # 1
   ```

8. Ship once by hand. Without a new run on the nodes, the command prints nothing.

   ```bash
   bash /root/ocloud-influx-shipper/ship_influx.sh once
   # (nothing, or lines as in the next step)
   ```

9. Start the service, make a short run on joule (30 s), and follow the log.

   ```bash
   systemctl start ocloud-shipper && journalctl -u ocloud-shipper -f
   # watch mode, every 60s, sources: joule, kepler
   # shipped <run_id> from joule (<n> points) -> infra-telemetry
   ```

kepler gives no line while its run folder is empty. If its folder or its SSH key is missing, the log shows `kepler: rsync failed` once, and joule continues.

**Rollback.** Stop the service, move the runs back, restore the files and start the service:

```bash
systemctl stop ocloud-shipper && cd /root/ocloud-influx-shipper/runs-mirror && find joule -mindepth 1 -maxdepth 1 -type d -exec mv -t . {} + && { rmdir joule kepler 2>/dev/null; tar -xzf /root/ocloud-shipper-backup.tgz -C /; } && systemctl daemon-reload && systemctl start ocloud-shipper
# (no output on success)
```

The older version reads the new marks as "shipped", so it ships no run twice.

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
