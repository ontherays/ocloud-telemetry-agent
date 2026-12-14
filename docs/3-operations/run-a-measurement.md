# Run a measurement

**Purpose:** capture one energy ladder or one single run on joule, and read the result.
**Status:** current on 2026-12-14. The commands come from the older guides, with paths corrected from the code. They were not run in this docs round.

## 1. Requirements

- Python 3.9 or later, with no extra packages for the `once` mode.
- `perf`, for the PMU collectors only.
- Root, because RAPL and the PMU need it.

Get the code and test it:

```bash
git clone https://github.com/ontherays/ocloud-telemetry-agent.git
cd ocloud-telemetry-agent
python3 -m tests.test_correctness
bash tools/test_classify.sh
```

The first test ends with "all correctness tests passed". The second shows 7 PASS.

The capture scripts are not executable in the repository (TB34). Start them with `bash`, as below.

## 2. Condition labels

`scripts/capture.sh` uses these conditions. Each one changes one thing.

| Condition | State | Label | Difference gives |
|---|---|---|---|
| A | No gNB | `A-<stack>-no-gnb` | Platform floor |
| B | gNB up, no UE | `B-<stack>-noUE` | B - A = static DU cost |
| C | gNB up, UE attached, no traffic | `C-<stack>-ue-noTraffic` | C - B = UE attach cost |
| D | gNB up, UE and iperf | `D-<stack>-iperf-<rate>` | D - C = traffic cost |

**Warning:** `tools/run_campaign.sh` uses other labels. There, C means iperf.

| Label of `run_campaign.sh` | State |
|---|---|
| `A-idle-no-gnb` | No gNB |
| `B-gnb-idle` | gNB up, no UE |
| `B-ue-gnb-attached` | gNB up, UE attached, no traffic |
| `C-iperf` | gNB up, iperf runs |

InfluxDB keeps only the first letter. Do not compare the letter C between the two scripts (TB4).

## 3. Controlled ladder

Deploy only one stack at a time. Start each condition with the matching state.

```bash
sudo bash scripts/capture.sh ocudu A
sudo bash scripts/capture.sh ocudu B
sudo bash scripts/capture.sh ocudu C
sudo bash scripts/capture.sh ocudu D 100M
bash scripts/analyze.sh ocudu
```

Use `oai` in place of `ocudu` for OAI. `analyze.sh` also accepts a date, for example `20260724`.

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

  ```bash
  PID=$(pgrep -x nr-softmodem | head -1)
  sudo cp /proc/$PID/root/tmp/du.conf ~/oai-du.conf.$(date -u +%Y%m%d-%H%M%S)
  ```

For OAI the script turns perf and uncore off, because OAI uses the PMU itself.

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

```bash
# OCUDU split
export GNB_ROLES="du:comm=odu;cu-up:comm=ocuup;cu-cp:comm=ocucp,required=0"
# OAI split
export GNB_ROLES="du:comm=nr-softmodem,cmdline~/tmp/du.conf;cu-up:comm=nr-cuup;cu-cp:comm=nr-softmodem,cmdline~/tmp/cucp.conf,required=0"

sudo -E python3 -m agent.main roles
```

The last command lists each role with its processes. Its exit code is 1 if a required role is missing.

## 6. Single run

With the `once` mode:

```bash
sudo -E python3 -m agent.once --label B-gnb-idle --window 30 --require-complete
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

## 7. Automatic detection

```bash
sudo bash tools/run_campaign.sh
sudo bash tools/run_campaign.sh --watch
```

The first command detects the state and makes one run. The second repeats until you press Ctrl-C. Stop it when the test ends. Without a gNB it makes an idle run about every 30 s and fills the InfluxDB bucket.

If the pod is Running but the gNB process is absent, the script reports this and makes no run.

## 8. Platform power from Redfish

Run the probe on a host that reaches the BMC. Use the run ID of the agent.

```bash
python3 tools/redfish_probe.py --url https://<bmc> --run-id <run_id> --window 30 --out redfish.csv
```

The probe asks for the password, or reads it from the variable `REDFISH_PASSWORD`.

## 9. Health check

```bash
sudo python3 -m agent.main health
```

Exit code 1 means a fault. The checks are in [metrics-catalog.md](../2-interfaces/metrics-catalog.md), section 6.

## 10. Output

Each run has its own folder: see [lab-parameters.md](lab-parameters.md), section 5. The files are described in [metrics-catalog.md](../2-interfaces/metrics-catalog.md). The scripts in `toolview/` show the raw rows, for example:

```bash
bash toolview/after_capture.sh
```

`tools/baseline.py` is a standalone script that reads cpuidle and RAPL once, without the agent.

`analyze.sh` first takes the mean of all samples in a run. Then it takes the mean of the runs. The shipper copies the runs to InfluxDB: see [influx-shipper.md](influx-shipper.md).

## 11. Troubleshooting

| Symptom | Cause and action |
|---|---|
| `agent dir not found` | The script cannot find the repository. Set `AGENT_DIR` to its path. |
| `No module named 'agent'` | Wrong folder. Change to the repository folder. |
| The agent hangs at start on OAI | perf processes of OAI block the PMU (TB20). Use the stack argument `oai`. If needed, stop the hanging OAI `perf stat` processes. |
| `threads SKIPPED` | No process matched. Check the stack argument or `GNB_ROLES`. |
| `capture failed` without a reason | The script hides the agent error (TB23). Run the command of section 6. |
| Two conditions give the same watts | The state did not change. Check it and capture again. |
| `no gnb-config.yml` | The configuration file was not found. Set `GNB_CONFIG_PATH`. |

After a reboot of joule, nothing starts by itself unless the DaemonSet is installed.

## 12. References

- `scripts/capture.sh`, `scripts/analyze.sh`, `tools/run_campaign.sh`, `agent/main.py:400-428`, `agent/roles.py`.
