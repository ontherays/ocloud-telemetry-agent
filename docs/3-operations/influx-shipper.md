# InfluxDB shipper

**Purpose:** install and operate the shipper on galileo that copies run files to InfluxDB.
**Status:** in use. The facts come from `influxDB/` and the older guides. The commands were not run in this docs round. Each block holds one command. A `# run from:` line gives the working folder. The lines after the command show the expected output. It comes from the code or from the normal output of the tool, not from a captured run. The service was active on 2026-12-14 (Ravi). The installed files on galileo were not checked: see [tracker.md](../tracker.md), section 3.

TD12 proposes to retire the shipper after the Prometheus path works.

## 1. Data path

joule cannot reach InfluxDB. galileo reaches both. The shipper pulls the run folders with rsync, converts the CSV files to line protocol and writes them. The run files on joule stay the authoritative record.

Addresses are in [lab-parameters.md](lab-parameters.md). The bucket is `infra-telemetry`. Older documents named `ocloud-metrics`, which was never used in the code.

## 2. File names

| Item | Name in the repository | Name on galileo |
|---|---|---|
| Shipper | `influxDB/influx.py` | The unit file expects `influx-ship.py` (TB5). |
| Launcher | `influxDB/ship_influx.sh` | Also called `ship.sh` in its own comments |
| systemd unit | `influxDB/ocloud-ship.service` | `ocloud-shipper.service` |
| Settings | not in the repository | `/etc/ocloud-shipper.env` |

The unit and the launcher point to `/root/ocloud-influx-shipper/influx-ship.py`. Copy `influx.py` to that name, or change the path in both files.

## 3. Installation

Run all commands on galileo as root, because the service uses the SSH key of root. The host needs Python 3.9 or later, rsync and a clone of this repository.

1. Create an SSH key and copy it to joule.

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
   JOULE_RUNS=sysadmin@<joule-address>:/mnt/debugging-logs/runs/
   MIRROR_DIR=/root/ocloud-influx-shipper/runs-mirror
   SHIP_INTERVAL=60
   NODE_NAME=joule
   ```

   Then limit the access to root:

   ```bash
   sudo chmod 600 /etc/ocloud-shipper.env
   # (no output on success)
   ```

4. Make the paths in the unit file match the installed files: see section 2.

5. Install the service.

   ```bash
   # run from: ~/ocloud-telemetry-agent/influxDB
   sudo cp ocloud-ship.service /etc/systemd/system/ocloud-shipper.service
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

## 4. Operation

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
# <date> <host> <unit>[<pid>]: [<time>] shipped <run_id> (<n> points) -> infra-telemetry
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
# run from: ~/ocloud-telemetry-agent/influxDB
bash ship_influx.sh once
# [ship.sh] URL=<url> org=<org> bucket=infra-telemetry mode=once
# [<time>] shipped <run_id> (<n> points) -> infra-telemetry
```

Ship everything again from the mirror folder:

```bash
# run from: ~/ocloud-telemetry-agent/influxDB
bash ship_influx.sh reship
# [ship.sh] URL=<url> org=<org> bucket=infra-telemetry mode=reship
# [<time>] shipped <run_id> (<n> points) -> infra-telemetry
```

The launcher also has the mode `watch`. Do not use it while the service runs, because the service already uses this mode.

The service starts by itself after a reboot of galileo. It restarts after a failure.

A shipped run gets the marker file `.shipped` in the mirror folder. A second shipment writes the same points again, so it is safe.

## 5. Data in InfluxDB

Every point has the tags `run_id`, `node` and `condition`. `condition` is the first letter of the label only (TB4).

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

## 6. Reading the data

- **InfluxDB UI.** Set the time range to the capture dates. Points have the capture time, not the shipping time.
- **Grafana.** Add an InfluxDB data source with the URL, the organisation, the bucket and a token with read access. Use `ocloud_power`, field `watts`, `name=package-1`, grouped by `condition`.
- **ETHOS.** It can read the same bucket with the tags `run_id` and `condition`.

## 7. Troubleshooting

| Symptom | Cause and action |
|---|---|
| `missing env` | The settings are not loaded. Use the service or the launcher. |
| `rsync failed`, permission denied on `gnb-config.yml` | The older guides say that this file is excluded. The code in the repository has no exclude rule, and it ships nothing after an rsync error (TB37). |
| rsync asks for a password | The SSH key is missing. Do step 1 of section 3 again. |
| A run in InfluxDB has too few samples | The run was shipped before it ended (TB38), or samples shared one second (TB6). Use `reship`. |
| `No tag keys found` in the UI | The time range is too short. |

`reship` corrects TB38 only after the next rsync pull. It does not correct TB6.

## 8. References

- `influxDB/influx.py`, `influxDB/ship_influx.sh`, `influxDB/ocloud-ship.service`.
