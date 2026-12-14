# Tracker

**Purpose:** the status of the rounds, the known bugs and the open checks.
**Status:** current on 2026-12-14. Update this file in every round.

## 1. Rounds

The scope of each round is in [plan.md](1-overview/plan.md).

| Round | Status | Branch | Merged commit | Notes |
|---|---|---|---|---|
| R0 | merged, follow-up in review | `split-role-support`, `docs-structure-and-plan`, follow-up `port-lab-doc-updates` | `6dfbd35` | The follow-up moved in the lab document work of 2026-11-19 and added `NOTICE`. |
| R1 | not started | - | - | - |
| R2 | not started | - | - | Needs TD11 and the checks for kepler and StarlingX |
| R3 | not started | - | - | Needs TD10 |
| R4 | not started | - | - | In `o2-focom-nfo` |
| R5 | not started | - | - | In the ETHOS repository |
| R6 | not started | - | - | - |

## 2. Bugs and later fixes

Statuses: open, planned R\<n\>, fixed, won't fix (with the reason). An ID is never used again. Planned rounds are proposals until Ravi confirms them.

Sources: **review** = review of 2026-12-10. **split plan** = split support plan of 2026-09-02. **R0** = found in this round on 2026-12-14. Every line reference was checked on the branch `docs-structure-and-plan`.

| ID | Found | Component and bug | File:line | Severity | Status | Planned round | Fixed in |
|---|---|---|---|---|---|---|---|
| TB1 | review | Sampler: perf and uncore run after the energy window, inside the same loop. The sum of `joules` is not the energy of the run. The perf, IPC and memory bandwidth windows do not overlap the RAPL window. | `agent/core/sampler.py:74-85`, `agent/collectors/uncore.py:169-203` | high | planned R1 | R1 | - |
| TB2 | review | Threads: the collector is dropped for the life of the agent if no gNB runs at agent start. | `agent/main.py:77-90`, `agent/collectors/threads.py:51-52` | high | planned R1 | R1 | - |
| TB3 | review | Redfish: the number of power supplies is stored as watts. | `agent/collectors/redfish.py:94-100`, used at `:105-110` | high | planned R1 | R1 | - |
| TB4 | review | Labels: two schemes. C means "UE, no traffic" in one script and "iperf" in the other. InfluxDB keeps only the first letter. | `scripts/capture.sh:58-63`, `tools/run_campaign.sh:12-17`, `influxDB/influx.py:102-106` | medium | planned R1 | R1 | - |
| TB5 | review | Shipper: the unit and the launcher run `influx-ship.py`. The repository file is `influx.py`. | `influxDB/ocloud-ship.service:10`, `influxDB/ship_influx.sh:15` | medium | planned R2 | R2 | - |
| TB6 | review | Shipper: timestamps have 1 s resolution, so samples can overwrite each other. String fields are not escaped. | `influxDB/influx.py:59-68`, `:80` | medium | planned R2 | R2 | - |
| TB7 | review | The default of `GNB_CONFIG_PATH` differs between the code and the DaemonSet. A run then logs "NOT reproducible". | `agent/config.py:38-39`, `deploy/daemonset.yaml:45-46` | low | planned R1 | R1 | - |
| TB8 | review | Stop: the wait (interval x 3 + 5 s) can be shorter than one slow loop (assumed). A late write then opens the CSV file again after the close. | `agent/main.py:291-292`, `agent/sinks/filesink.py:48-59` | medium | planned R1 | R1 | - |
| TB9 | review, corrected in R0 | If the isolated CPU set is empty, perf is skipped and no reason is recorded. uncore still runs, and reads the C-states of all CPUs. | `agent/main.py:92-107`, `agent/collectors/uncore.py:180` | low | planned R1 | R1 | - |
| TB10 | review | Port 5010 is also the port of `cpu_service.py`. A collision on joule is assumed. | `agent/config.py:60` | medium | planned R1 | R1 | - |
| TB11 | review | The REST API has no authentication. The pod runs as root with SYS_ADMIN, PERFMON, SYS_PTRACE and hostPID. A POST writes to a host path. | `agent/api/rest.py:32-46`, `deploy/daemonset.yaml:18`, `:28-35` | high | planned R1 | R1 | - |
| TB12 | review | Redfish: TLS verification is off by default. | `agent/collectors/redfish.py:25`, `:31` | medium | planned R1 | R1 | - |
| TB13 | review | Health: the VF drop count is read by position in the text. | `agent/collectors/health.py:171-172` | low | planned R1 | R1 | - |
| TB14 | review | The PM dictionary lists metrics that the agent does not collect, and units that differ. Full list: [metrics-catalog.md](2-interfaces/metrics-catalog.md), section 7. | `pm-dictionary/ocloud-du-pm-dictionary.json:63-67`, `:93-94` | medium | planned R1 | R1 | - |
| TB15 | review | The time stamp of an O2 record is its creation time, not the measurement time. | `o2/measurement_job.py:39` | low | planned R3 | R3 | - |
| TB16 | review | Threads: the socket comes from the last CPU at the end of the window. Threads that start in the window are dropped. | `agent/collectors/threads.py:140-149` | low | planned R1 | R1 | - |
| TB17 | review | The documents disagreed with the code: InfluxDB shipper listed as not built, wrong bucket name, 10 collectors in place of 11, missing folders, wrong script path, an OCUDU result stated as general. | old `README.md`, `docs/BLUEPRINT.md`, `docs/architecture.md` | medium | fixed | R0 | branch `docs-structure-and-plan` |
| TB18 | R0 | Roles: the restart record is kept for the life of the agent. After one gNB restart, every later run reports `roles_restarted`. | `agent/roles.py:251-252`, `agent/main.py:231-283` | medium | planned R1 | R1 | - |
| TB19 | R0 | Health in the pod: the image has no `pmc` and no `iptables-save`, `/var/run` is not mounted, and there is no host network. PTP state is unknown, and the route check sees the pod network. | `Dockerfile:6-8`, `deploy/daemonset.yaml:75-77`, `agent/collectors/health.py:73-173` | medium | planned R1 | R1 | - |
| TB20 | R0 | perf: the start probe has no timeout. A hang on OAI is on record (findings F7). | `agent/collectors/perf.py:38-41` | medium | planned R1 | R1 | - |
| TB21 | R0 | `/snapshot` always blocks for about 6 s and samples several times. Its description says one sample. | `agent/api/rest.py:54-62` | low | planned R1 | R1 | - |
| TB22 | R0 | Redfish: the columns `watts` and `capacity_watts` are always empty in the agent output. | `agent/collectors/redfish.py:105-110`, `agent/sinks/filesink.py:29-30` | low | planned R1 | R1 | - |
| TB23 | R0 | `capture.sh` hides the error text of the agent. | `scripts/capture.sh:119-122` | low | planned R1 | R1 | - |
| TB24 | split plan | The scripts have no split conditions. Condition A passes while an OCUDU split runs, because no process is named `gnb`. `DEPLOYMENT` is free text. Conditions A to C ignore the rate argument. Package-0 is called a control in every case. | `scripts/capture.sh:58-82`, `:117`, `:159`, `scripts/analyze.sh:23`, `tools/run_campaign.sh:112-148` | high | planned R1 | R1 | - |
| TB25 | split plan | OAI runs archive the OCUDU configuration and record `gnb_config_archived: true`. | `scripts/capture.sh:54`, `agent/config.py:38-39` | medium | planned R1 | R1 | - |
| TB26 | split plan | OAI runs have no delivered frequency, because one switch turns off all uncore data. | `scripts/capture.sh:54`, `agent/collectors/uncore.py:173-177` | medium | planned R1 | R1 | - |
| TB27 | split plan | Roles, threads and Redfish tables are not shipped to InfluxDB. | `influxDB/influx.py:118-182` | low | planned R2 | R2 | - |
| TB28 | split plan | The manifest has no RAPL power limits, no turbo state, no idle-state settings per core and no hash of the configuration. | `agent/collectors/topology.py:36`, `:100-121` | low | planned R1 | R1 | - |
| TB29 | split plan | The agent is not pinned to a CPU, and its own CPU cost is not recorded (TD7, TD47). | `scripts/capture.sh:119`, `deploy/daemonset.yaml` | medium | planned R2 | R2 | - |
| TB30 | split plan | The loader reads 5 of 11 tables. The viewer has no roles table. The reports leave out DRAM. | `analysis/load.py:16`, `toolview/show.py`, `scripts/analyze.sh:25-26` | low | planned R1 | R1 | - |
| TB31 | split plan | Health is checked only at the run start. A PTP loss in the run is not visible. | `agent/main.py:268-274` | low | planned R1 | R1 | - |
| TB32 | split plan | No check of the spread between repeated runs, or of the thread placement. | `scripts/analyze.sh:47-50` | low | planned R1 | R1 | - |
| TB33 | R0 | The launcher names files that do not exist (`GUIDE.md`, `ship.sh`). | `influxDB/ship_influx.sh:5-7`, `:20` | low | planned R2 | R2 | - |
| TB34 | R0 | The capture scripts are not executable in git, but their help text starts them directly. | `scripts/capture.sh:4`, `scripts/analyze.sh:4` | low | planned R1 | R1 | - |
| TB35 | split plan | The achieved data rate is not stored with the run (TD45). | `agent/sinks/filesink.py:13-39` | low | open | R5 or later | - |
| TB36 | R0 | Report text is out of date: the retraction of the busy-poll claim is not valid for OAI, and next step 6 of the findings is done. The reports are frozen, so Ravi decides. | `docs/4-reports/findings-ledger.md`, `docs/4-reports/findings.md` | low | open | Ravi decides | - |
| TB37 | R0 | Shipper: there is no exclude rule for `gnb-config.yml`, and any rsync error stops the shipping cycle. If that file is not readable, nothing is shipped (assumed). The older guides say that it is excluded. | `influxDB/influx.py:208-222` | medium | planned R2 | R2 | - |
| TB38 | R0 | Shipper: a run is shipped and marked before it has ended, because `summary.json` is not checked. The later samples are then never shipped. An empty run is also marked as shipped. | `influxDB/influx.py:187-188`, `:225-240` | high | planned R2 | R2 | - |
| TB39 | R0 follow-up, 2026-12-14 | The lab documents of 2026-11-19 disagreed with the code: the pod capabilities left out SYS_ADMIN, the capture scripts had their old place in the repository root, and the launcher was called `ship.sh`. | `deploy/daemonset.yaml:31-35`, `scripts/`, `influxDB/ship_influx.sh` | low | fixed | R0 follow-up | branch `port-lab-doc-updates` |

## 3. Open checks

Ravi runs these checks later. No check was made in R0.

| Topic | Question | How to check |
|---|---|---|
| joule | Which agent runs now: DaemonSet, by hand, or none? What uses port 5010? | Look at the pods in the agent namespace, the processes and the listening ports |
| kepler | CPU and socket layout, isolated CPU set, RAPL domains, perf paranoid level | Read the CPU, powercap and kernel settings in sysfs and procfs |
| kepler | Fronthaul interface, NUMA node of the VF, PTP socket and domain | Read the network and PCI entries in sysfs, and the PTP service settings |
| StarlingX | Version of `oran-o2` | Show the application on the active controller |
| StarlingX | CPU assignment of joule and kepler | List the host CPUs and their functions on the active controller |
| StarlingX | Is the agent DaemonSet deployed? Which taints do the nodes have (a radio taint is planned)? | List the DaemonSets and describe the nodes |
| StarlingX | Does the platform label pin our pod to platform cores (TD7)? | Start the pod with the label and read its CPU affinity |
| galileo | Unit name, installed file name and last results of the shipper | Read the installed unit, its folder and its log |
| galileo | Are runs in InfluxDB cut short (TB38)? | Compare the number of points of some runs with the rows in their CSV files |
| Publication | Did the August conference energy numbers use mean watts or summed joules (TB1)? | Read the analysis that made the numbers |
| Findings | OCUDU idle CPU use differs: near 0 % in findings F6, and 14.6 to 14.8 % in August | Compare the run configurations and the calculation |
| Split | Does the role model work on a deployed split gNB? | Run the gates in [plan.md](1-overview/plan.md), section 4.3 |
| Repository | decide whether the sideloader comparison stays (bmwlab commit 8817b80 deletes it) | Ravi decides |
| Repository | Does anything outside the repository use the old folder name `sripts`? | Search the clone on joule, the cron entries and the shipper folder on galileo |

## 4. Tracked elsewhere

These two items belong to the `o2-focom-nfo` repository. They have no TB number here.

- The example RAPL sidecar.
- The FOCOM kubeconfig route.

## 5. Rules

A bug found outside the current task gets a row in section 2.
It is fixed only in a planned round, on its own branch (TD14 in [design.md](1-overview/design.md)).

## 6. References

- Code at the branch `docs-structure-and-plan`. Split support plan: git history, commit `d5df1ec`.
