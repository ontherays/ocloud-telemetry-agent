# Run a measurement

**Purpose:** capture one energy ladder or one single run on joule, and read the result.
**Status:** current on 2026-12-14. The commands come from the older guides, with paths corrected from the code. They were not run in this docs round. Each block names its host. A `# run from:` line gives the working folder. The lines after the command show the expected output. It comes from the code or from the normal output of the tool, not from a captured run.

## 0. Variables

Run this block first, in every new shell. The values come from [lab-parameters.md](lab-parameters.md).

**joule, galileo and KVM**

```bash
GALILEO=192.168.8.35; JOULE=192.168.206.82; KEPLER=192.168.206.238; BMC=192.168.8.222   # lab addresses. Expected: no output
```

Some commands also need a value that changes with each test: `UE_IP`, `RUN_ID` or `BMC_CA`. Such a command stops with a message if the value is not set, and changes nothing.

## 1. Requirements

- Python 3.9 or later, with no extra packages for the `once` mode.
- `perf`, for the PMU collectors only.
- Root, because RAPL and the PMU need it.

Get the code and test it:

**joule**

```bash
# run from: ~
git clone https://github.com/ontherays/ocloud-telemetry-agent.git
# Cloning into 'ocloud-telemetry-agent'...
```

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
python3 -m tests.test_correctness
# ...
# all correctness tests passed
```

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
bash tools/test_classify.sh
# ...
# pass=9 fail=0
```

The guides assume a clone in `~/ocloud-telemetry-agent`. Use your own path if it differs. A clone of the lab copy has the folder name `ravi-ocloud-telemetry-agent`.

The capture scripts are not executable in the repository (TB34). Start them with `bash`, as below.

## 2. Condition labels

The scripts use the condition IDs of the telemetry contract (TD56). Each condition of the ladder changes one thing.

| Argument of `capture.sh` | State | Label | Difference gives |
|---|---|---|---|
| A | No gNB | `A_no_gnb-<stack>` | Platform floor |
| B | gNB up, no UE | `B_gnb_noUE-<stack>` | B - A = static DU cost |
| C | gNB up, UE attached, no traffic | `C_ue_noTraffic-<stack>` | C - B = UE attach cost |
| D | gNB up, UE and iperf | `D_iperf-<stack>-<rate>` | D - C = traffic cost |

`tools/run_campaign.sh` uses the same IDs without a stack. It makes no run if the UE count is unknown, or if iperf runs without a UE.

Runs of the older scripts keep their names. `analyze.sh` and the shipper read them as condition IDs: see [telemetry-contract.md](../2-interfaces/telemetry-contract.md), section 5.1. An old `B-gnb-idle` or `C-iperf` run keeps the note `UE_not_verified` in `analyze.sh`.

## 3. Controlled ladder

Deploy only one stack at a time. Start each condition with the matching state.

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
# no gNB runs
sudo bash scripts/capture.sh ocudu A
# [capture] stack=ocudu condition=A label=A_no_gnb-ocudu runs=3 window=30s
# ...
# MEAN of 3 runs   PACKAGE1_W   PACKAGE0_W
```

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
# gNB up, UE detached
sudo bash scripts/capture.sh ocudu B
# [capture] stack=ocudu condition=B label=B_gnb_noUE-ocudu runs=3 window=30s
# ...
# MEAN of 3 runs   PACKAGE1_W   PACKAGE0_W
```

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
# UE attached, no traffic
sudo bash scripts/capture.sh ocudu C
# [capture] stack=ocudu condition=C label=C_ue_noTraffic-ocudu runs=3 window=30s
# ...
# MEAN of 3 runs   PACKAGE1_W   PACKAGE0_W
```

Before condition D, start a long iperf on the core host. Set `UE_IP` to the address that the core gave the UE at the attach. This example runs for 150 s, with a rate that matches the label:

**galileo (core host)**

```bash
iperf3 -c "${UE_IP:?set UE_IP to the address of the UE}" -p 8889 -u -b 100M -t 150 -l 1200
# one line per second with the rate
```

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
# traffic flows at the rate in the label
sudo bash scripts/capture.sh ocudu D 100M
# [capture] stack=ocudu condition=D label=D_iperf-ocudu-100M runs=3 window=30s
# ...
# MEAN of 3 runs   PACKAGE1_W   PACKAGE0_W
```

For the next rate, start iperf again at that rate and repeat condition D. Then read the whole ladder:

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
bash scripts/analyze.sh ocudu
# ...
# LADDER SUMMARY (group means, sorted by energy)
# ...
```

`analyze.sh` without an argument shows both stacks. It also accepts `oai` or a date, for example `20260724`.

Check the mean after each condition before you continue. If it looks wrong, stop and find the cause.

For the OAI ladder:

1. Stop OCUDU completely and deploy OAI.
2. Check that no OCUDU gNB runs:

   **joule**

   ```bash
   pgrep -x gnb
   # (no output: no gNB process)
   ```

3. Repeat conditions A to D with `oai` in place of `ocudu`.

The script does these steps:

1. It stops if the other stack runs.
2. It stops if the gNB state does not match the condition.
3. It asks you to confirm the UE and the traffic.
4. It makes 3 runs of 30 s. Set `RUNS` and `WINDOW` to change this.
5. It prints the mean watts of each socket.

You must check these points yourself:

- **The rate.** The label holds the rate that you type. iperf runs on another host. Start it before condition D, and let it cover all runs.
- **The UE.** Check the UE count on the gNB before you confirm.
- **The OAI configuration.** The script archives the OCUDU file for OAI runs too (TB25). Save the OAI file once per ladder:

  **joule**

  ```bash
  sudo cp /proc/$(pgrep -x nr-softmodem | head -1)/root/tmp/du.conf ~/oai-du.conf.$(date -u +%Y%m%d-%H%M%S)
  # (no output on success)
  ```

For OAI the script turns perf and uncore off, because OAI uses the PMU itself.

The PTP, fronthaul and NUMA values of the node have no default. Without them, `health.json` skips these checks. To include them, give the script the settings file of the node. Make the file once from the ConfigMap:

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
mkdir -p ~/node-config && sed -n '/^  joule.env: |/,/^  [a-z]*\.env: |/p' deploy/base/nodes.yaml | sed '1d;$d;s/^    //' > ~/node-config/joule.env; wc -l < ~/node-config/joule.env
# 17
```

Then start the script with `sudo env NODE_CONFIG_DIR=$HOME/node-config NODE_NAME=joule bash scripts/capture.sh ocudu A`.

## 4. Validity checks

| Check | Meaning of a failure |
|---|---|
| A < B < C, and C is not above D | The state did not change between two conditions |
| Monolithic gNB: package-0 stays flat in every condition | Something else used socket 0 |
| Split gNB: package-0 can rise | The CU-UP runs on socket 0, so this is a result, not a fault |
| Small spread in a condition (about 0.1 to 0.3 W) | The state changed during the capture |
| One gNB configuration per ladder | The conditions are not comparable |

The last line of the script states a fixed package-0 value for every condition. It is valid only for a monolithic gNB (TB24).

## 5. Split gNB

`capture.sh` has no split conditions yet (TB24). Declare the roles and use the `once` mode.

A role has a name and matchers. A semicolon separates roles. A comma separates matchers, and all of them must match.

| Matcher | Match |
|---|---|
| `comm=` | Exact process name. The kernel cuts names at 15 characters, and the agent allows for this. |
| `comm~` | Part of the process name |
| `cmdline~` | Part of the command line |
| `cgroup~` | Part of the cgroup path |
| `pid=` | Process ID |
| `required=0` | The role is optional |
| `with=ROLE`, `without=ROLE` | The match counts only while ROLE runs, or does not run, on the node |
| `\|\|` | Separates two alternative matches of one role |

The modes of ETHOS need no `GNB_ROLES` ([architecture.md](../1-overview/architecture.md), section 5.1). The examples below are for the older process names.

For an OCUDU split:

**joule**

```bash
export GNB_ROLES="du:comm=odu;cu-up:comm=ocuup;cu-cp:comm=ocucp,required=0"
# (no output on success)
```

For an OAI split:

**joule**

```bash
export GNB_ROLES="du:comm=nr-softmodem,cmdline~/tmp/du.conf;cu-up:comm=nr-cuup;cu-cp:comm=nr-softmodem,cmdline~/tmp/cucp.conf,required=0"
# (no output on success)
```

Check the roles in the same shell:

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
sudo -E python3 -m agent.main roles
# deployment: split
#   ROLE   OK        pids=PIDS   RULE
```

This command lists each role with its processes. Its exit code is 1 if a required role is missing.

## 6. Single run

With the `once` mode:

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
sudo -E python3 -m agent.once --label B_gnb_noUE-ocudu --window 30 --require-complete
# { ... "run_id": "RUN_ID" ... }
# run dir: /mnt/debugging-logs/runs/RUN_ID
```

| Option | Meaning |
|---|---|
| `--label` | Label of the run (required) |
| `--window` | Seconds, default 30 |
| `--meta` | JSON object, stored in the manifest |
| `--require-complete` | Exit code 1 if the run has no usable data |
| `--require-roles` | Exit code 1 if a required role is missing |
| `--min-samples` | Minimum number of samples |

The summary goes to stdout as JSON. The log goes to stderr.

With the REST API: see [agent-rest-api.md](../2-interfaces/agent-rest-api.md).

### 6.1 CPU rows in InfluxDB

The shipper sends the CPU rows (`cores.csv`, measurement `ocloud_cpu`) only for a run with `"ship_cpu": true` in `meta`. The default is off. Turn it on only for a run that you choose to observe. `cores.csv` stays in the run folder in every case.

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
sudo -E python3 -m agent.once --label D_iperf-ocudu-cpu --window 30 --meta '{"ship_cpu": true}' --require-complete   # Expected: { ... "run_id": "RUN_ID" ... }
```

**KVM**

```bash
curl -s -m 10 -X POST -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" -d '{"label": "D_iperf-ocudu-cpu", "meta": {"ship_cpu": true}}' http://"${KEPLER:?run the variables block first}":5010/experiment/start | head -c 80   # Expected: {"run_id": "2026...-D_iperf-ocudu-cpu-...", ...
```

Only the JSON value `true` turns it on. The text `"true"` does not (`influxDB/influx_ship.py:189`).

## 7. Automatic detection

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
sudo bash tools/run_campaign.sh
# [campaign] state: LABEL
# [campaign] why:   REASON
# [campaign] capturing 30s ...
# the run summary
```

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
sudo bash tools/run_campaign.sh --watch
# [campaign] watch mode: re-detect + capture each cycle. Ctrl-C to stop.
# ...
```

The first command detects the state and makes one run. The second repeats until you press Ctrl-C. Stop it when the test ends. Without a gNB it makes an idle run about every 30 s and fills the InfluxDB bucket.

If the pod is Running without a gNB process, the script reports this and makes no run. It does the same for an unknown UE count, and for iperf without a UE.

## 8. Platform power from Redfish

Run the probe on the KVM, which reaches the BMC. Set `RUN_ID` to the run ID of the agent, and `BMC_CA` to the certificate file of the BMC.

**KVM**

```bash
# run from: ~/ocloud-telemetry-agent
python3 tools/redfish_probe.py --url https://$BMC --ca-file "${BMC_CA:?set BMC_CA}" --run-id "${RUN_ID:?set RUN_ID}" --window 30 --out redfish.csv
# wrote N samples -> redfish.csv
```

The probe asks for the password, or reads it from the variable `REDFISH_PASSWORD`.

The probe verifies the TLS certificate of the BMC. `--ca-file` names the certificate of the BMC or of its CA. `--insecure` turns the check off. Another host can then read the password, so use it only in the closed lab network.

## 9. Health check

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
sudo env NODE_CONFIG_DIR=$HOME/node-config NODE_NAME=joule python3 -m agent.main health
# { "ts_utc": "TIME", "ok": true, "issues": [], ... }
```

The folder `~/node-config` comes from section 3. Exit code 1 means a fault. The checks are in [metrics-catalog.md](../2-interfaces/metrics-catalog.md), section 6.

## 10. Output

Each run has its own folder: see [lab-parameters.md](lab-parameters.md), section 5. The files are described in [metrics-catalog.md](../2-interfaces/metrics-catalog.md). The scripts in `toolview/` show the raw rows, for example:

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
bash toolview/after_capture.sh
# all tables of the newest run, in a pager: press q to quit
```

`tools/baseline.py` is a standalone script that reads cpuidle and RAPL once, without the agent.

`analyze.sh` first takes the mean of all samples in a run. Then it takes the mean of the runs. The shipper copies the runs to InfluxDB: see [influx-shipper.md](influx-shipper.md).

## 11. Run retention

The agent service protects the file system of the run folder (TD61). It checks the folder one minute after its start and then every hour. The `once` mode does not do this.

| Rule | Default | Setting |
|---|---|---|
| A closed run becomes `<run_id>.tar.gz` this number of days after its end | 30 | `RUNS_COMPRESS_AFTER_DAYS` |
| If all runs together use more than this number of MB, the oldest archives are deleted first, then the oldest closed runs | 2048 | `RUNS_MAX_MB` |

The value 0 turns a rule off. On joule and kepler, compression is off at the start (TD61). These runs and files are never touched:

- an active run, and every run without `summary.json`;
- for the size rule, a run that ended less than 7 days ago;
- a file or folder whose name is not a run ID, and a link.

The agent does no retention work while a run is active. It deletes a folder only after it compared the archive with the folder, byte for byte. Each action is in the log and in `GET /health`: see [agent-rest-api.md](../2-interfaces/agent-rest-api.md), section 7.

If the rules can free no more space, the log has a warning and `above_limit` is `true`.

`analyze.sh` and `toolview/` read folders only. To read a compressed run, set `RUN_ID` and unpack the run into another folder:

**joule**

```bash
mkdir -p ~/old-runs && tar -xzf /mnt/debugging-logs/runs/"${RUN_ID:?set RUN_ID}".tar.gz -C ~/old-runs
# (no output on success)
```

**joule**

```bash
# run from: ~/ocloud-telemetry-agent
RUNS_DIR=~/old-runs bash scripts/analyze.sh
# ... LADDER SUMMARY (group means, sorted by energy) ...
```

## 12. Troubleshooting

| Symptom | Cause and action |
|---|---|
| `agent dir not found` | The script cannot find the repository. Set `AGENT_DIR` to its path. |
| `No module named 'agent'` | Wrong folder. Change to the repository folder. |
| `no detailed measurements in this run` | The gNB uses the PMU itself, or its stack is unknown. The run continues as a light run. |
| `roles incomplete` | No process matched. Check the stack argument or `GNB_ROLES`. |
| `capture failed` without a reason | The script hides the agent error (TB23). Run the command of section 6. |
| Two conditions give the same watts | The state did not change. Check it and capture again. |

A controlled ladder uses its own `once` process. The agent service on joule is separate: see [deploy-daemonset.md](deploy-daemonset.md).

## 13. References

- `scripts/capture.sh`, `scripts/analyze.sh`, `tools/run_campaign.sh`, `agent/main.py`, `agent/roles.py`, `agent/retention.py`.
