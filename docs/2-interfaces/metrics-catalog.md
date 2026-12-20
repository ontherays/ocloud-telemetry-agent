# Metrics catalog

**Purpose:** every metric that the agent writes, its name in the PM dictionary, and its measurement ID in the telemetry contract.
**Status:** current on 2026-12-17, from the code of branch `metrics-endpoint`. A test compares section 8 with the code. The Prometheus names of `/metrics` are in section 9 (TD5, TD81 in [design.md](../1-overview/design.md)).

## 1. Common columns

Every table is a CSV file in the run folder. The schema is in `agent/sinks/filesink.py:13-39`.

| Column | Unit | Meaning |
|---|---|---|
| `t_utc` | UTC time, 1 s resolution | Time of the sample |
| `t_offset_s` | s | Monotonic time since the run start. Use this column to correlate tables. |
| `elapsed_s` | s | Measured length of the interval, from the middle of one read to the middle of the next |
| `window_s` | s | Configured length of a perf or uncore window. These windows have their own times. |

The labels `node`, `run_id` and `label` are not columns. They are in `manifest.json`.

## 2. Energy and power

| Table | Metric | Unit | Labels | Source | PM dictionary name |
|---|---|---|---|---|---|
| `power` | `joules` | J per window | `domain`, `name`, `socket` | RAPL `energy_uj`, difference over the window | `ECnodePackage` (name `package-N`), `ECnodeDram` (name `dram`) |
| `power` | `watts` | W | same | `joules` / `elapsed_s` | not in the dictionary per socket |
| `power` | `wrapped` | true or false | same | Counter wrapped in this window | - |
| `redfish` | `avg_watts` | W | - | Mean of two Redfish power readings | `PowerConsumed` (closest match) |
| `redfish` | `joules` | J per window | - | `avg_watts` x `elapsed_s` | `ECnodePlatform` |
| `redfish` | `watts`, `capacity_watts` | W | - | Never filled by the agent (TB22) | `PowerConsumed`, `PowerCapacity` |

The sum of `joules` is the energy between the first and the last sample. In runs of an older agent with perf or uncore on, it is not (TB1): use the mean of `watts` there. A manifest without `agent_version` shows an older agent. The Redfish table exists only if `REDFISH_URL` is set. `tools/redfish_probe.py` writes its own `redfish.csv` with `watts`, `avg_watts`, `max_watts`, `min_watts` and `capacity_watts`.

**Baseline note.** On joule, the agent can run on the CPUs 0, 1, 4, 8 and 12. CPU 1 is on socket 1, the DU socket. The values of `package-1` thus include a part of the cost of the agent, also in `A_no_gnb`. This cost is in every condition. The difference between two conditions removes it only if the load of the agent is equal in both (assumed). See [architecture.md](../1-overview/architecture.md), section 6.

## 3. CPU

| Table | Metric | Unit | Labels | Source | PM dictionary name |
|---|---|---|---|---|---|
| `cores` | `ps_busy_pct` | percent | `cpu`, `isolated` | `/proc/stat` | `cpuAverageUtilization` |
| `cores` | `ps_user`, `ps_system`, `ps_irq`, `ps_softirq`, `ps_iowait`, `ps_steal` | percent | same | `/proc/stat` | - |
| `cores` | `idle_total_s` | s | same | cpuidle `time`, all states added | `cpuCStateResidency` |
| `cores` | `idle_<state>_s` | s | same | cpuidle `time` of one state. The name comes from the node, for example `idle_POLL_s` and `idle_C1_s`. One column for each state, after the old columns | - |
| `cores` | `idle_busy_pct` | percent | same | 100 % minus the idle share | `c0Residency` |
| `cores` | `idle_stale` | true or false | same | The counter did not advance. Do not use this row for idle values. | - |
| `threads` | `cpu_pct` | percent of one CPU | `role`, `pid`, `tid`, `comm`, `socket` | `/proc/<pid>/task/<tid>/stat` | `cpuTime` (closest match) |
| `threads` | `last_cpu`, `migrated`, `allowed` | CPU, true or false, CPU list | same | same, and `status` | - |
| `roles` | `cpu_pct` | percent of one CPU, sum | `role`, `socket` | Sum over the threads | - |
| `roles` | `n_procs`, `n_threads` | count | same | same | - |
| `roles` | `restarted` | true or false | same | A process of the role changed in this run | - |
| `cpufreq` | `cur_freq_mhz` | MHz | `cpu` | cpufreq sysfs: the requested frequency | - |
| `thermal` | `temp_c` | degrees C | `zone`, `type` | Thermal zones in sysfs | `cpuTemperature` |

## 4. PMU counters

These tables exist only in a run that asks for them, and never while OAI uses the PMU.

| Table | Metric | Unit | Labels | Source | PM dictionary name |
|---|---|---|---|---|---|
| `perf` | `ipc` | ratio | isolated CPUs | perf instructions / cycles | `instructionsPerCycle` |
| `perf` | `mpki` | misses per 1000 instructions | same | perf cache-misses | `mpki` |
| `perf` | `instructions` | count per window | same | perf | `instructionsRetired` |
| `perf` | `cycles`, `cache_misses` | count per window | same | perf | - |
| `perf` | `context_switches`, `cpu_migrations` | count per window | same | perf | `contextSwitches`, `cpuMigrations` |
| `freq_delivered` | `delivered_ratio` | ratio to the base frequency | all CPUs | `aperf` / `mperf` | `cpuFrequencyDelivered` (closest match) |
| `freq_delivered` | `aperf`, `mperf`, `tsc` | count per window | all CPUs | msr PMU | - |
| `cstate_hw` | `c1_residency`, `c6_residency` | count per window | isolated CPUs | cstate_core PMU | - |
| `membw_socket` | `read_mib`, `write_mib`, `total_mib` | MiB per window | `socket` | uncore IMC counters, perf `--per-node` | - |

## 5. Run files

| File | Content |
|---|---|
| `manifest.json` | Run ID, label, `meta`, start time, agent version, measurement IDs, node facts, configuration, collectors that ran and skipped collectors, resolved roles |
| `summary.json` | `duration_s`, `n_samples`, `completeness`, `roles_complete`, `roles_missing`, `roles_restarted`, `sampler_errors`, `measurements`, `detailed_stopped` |
| `health.json` | One health snapshot at the run start |
| `gnb-config.yml` | Only in runs before 2026-12-15: a copy of the gNB configuration. The agent no longer archives it (TD65). |

The run ID is `<UTC time>-<first 40 characters of the label>-<6 hex digits>`. The completeness check needs `power.csv` and `cores.csv` with data, at least `MIN_SAMPLES` samples, and 80 % of the requested window (`agent/core/run.py:68-118`).

## 6. Health values

| Check | Healthy value | Source |
|---|---|---|
| PTP | `ptp4l` and `phc2sys` run. Offset below 100 ns. A grandmaster is present. | `pgrep`, `pmc` |
| Time offset | TAI minus UTC is about 37 s | kernel clocks |
| Firewall and routes | Same hash as the first reading | `iptables-save`, `/proc/net/route` |
| Fronthaul link and VF | Link up, no TX drops | sysfs, `ip link` |

One check takes about 40 ms. It runs at most every 120 s. A missing tool, a missing setting or no answer from `ptp4l` gives an unknown state, not a fault.

## 7. PM dictionary

File: `pm-dictionary/ocloud-du-pm-dictionary.json`, version 0.2.0. A test compares it with section 8: each measurement ID except `health.ptp_vf` has an entry, with the same unit. The field `agentMeasurementId` holds the ID.

| Dictionary entry | Status in the dictionary |
|---|---|
| `runDelay`, `pollBusyness` | `not-collected` |
| `AveragePowerConsumed`, `MaxPowerConsumed`, `MinPowerConsumed`, `ECnodeOther` | `not-computed` |
| `ECnodePlatform`, `PowerConsumed`, `PowerCapacity` | `available-offnode`: from Redfish on another host |
| `ECnodeCore`, `ECnodeUncore`, `ECnodeAcc` | `UNAVAILABLE` on this hardware |

## 8. Measurement IDs of the telemetry contract

These IDs are for contract version 1: see [telemetry-contract.md](telemetry-contract.md), section 3. The route `/catalog` serves them. The columns behind each ID are in sections 2 to 6.

| ID | Group | Unit | Scope | Collector | Table and column | Mode | Window query | Stack limit | PM dictionary name |
|---|---|---|---|---|---|---|---|---|---|
| `energy.package` | energy | J | socket | rapl | `power`, name `package-N` | light | yes | none | `ECnodePackage` |
| `energy.dram` | energy | J | socket | rapl | `power`, name `dram` | light | yes | none | `ECnodeDram` |
| `cpu.core_busy` | cpu | percent | CPU | procstat | `cores`, `ps_busy_pct` | light | no | none | `cpuAverageUtilization` |
| `cpu.idle_residency` | cpu | s | CPU | cpuidle | `cores`, `idle_total_s` | light | no | none | `cpuCStateResidency` |
| `cpu.role_socket` | cpu | percent of one CPU | role and socket | threads | `roles`, `cpu_pct` | light | yes | none. A gNB must run. | `roleCpuTime` |
| `cpu.thread` | cpu | percent of one CPU | thread | threads | `threads`, `cpu_pct` | light | no | none. A gNB must run. | `cpuTime` |
| `platform.frequency` | platform | MHz, requested | CPU | cpufreq | `cpufreq`, `cur_freq_mhz` | light | no | none | `cpuFrequencyRequested` |
| `platform.thermal` | platform | degrees C | thermal zone | cpufreq | `thermal`, `temp_c` | light | no | none | `cpuTemperature` |
| `health.ptp_vf` | health | state | node | health | `health.json` | light | no | none | none |
| `hw.ipc_mpki` | hw | ratio, and misses per 1000 instructions | isolated CPUs | perf | `perf`, all columns | detailed | no | not for OAI | `instructionsPerCycle`, `mpki` |
| `hw.delivered_freq` | hw | ratio | all CPUs | uncore | `freq_delivered`, `delivered_ratio` | detailed | no | not for OAI | `cpuFrequencyDelivered` |
| `hw.cstate` | hw | count per window | isolated CPUs | uncore | `cstate_hw` | detailed | no | not for OAI | `cpuCStateHardwareCount` |
| `hw.membw` | hw | MiB per window | socket | uncore | `membw_socket` | detailed | no | not for OAI | `memoryBandwidth` |
| `power.platform_redfish` | power | W | node | redfish | `redfish`, `avg_watts` | light | no | Out of scope in version 1 | `PowerConsumed` |

Notes:

- The `numa` collector has no ID. It writes facts of the node to `manifest.json`, not a measurement.
- `cpu.role_socket` and `cpu.thread` give values from the time that the gNB starts. The roles are `cu` and `du` for a split gNB and `gnb` for a mono gNB ([architecture.md](../1-overview/architecture.md), section 5).
- `hw.ipc_mpki` and `hw.cstate` are unavailable on a node without isolated CPUs.
- "Not for OAI" applies when at least one function in the configuration is an OAI function.

## 9. Prometheus metrics

The route `/metrics` of the agent serves these families, with the prefix `ocloud_telemetry_` (`agent/api/metrics.py`). Each counter starts at 0 when the agent starts. There is no power gauge: Prometheus derives the power with `rate()` (TD81).

| Metric | Type | Labels | Source | PM dictionary name |
|---|---|---|---|---|
| `ocloud_telemetry_rapl_energy_joules_total` | counter, J | `node`, `socket`, `domain` (`package` or `dram`) | RAPL `energy_uj`, wrap corrected (`agent/collectors/rapl.py`, `increments`) | `ECnodePackage` (`domain="package"`), `ECnodeDram` (`domain="dram"`) |
| `ocloud_telemetry_role_cpu_seconds_total` | counter, s | `node`, `socket`, `role` | The role series of `cpu.role_socket`. The roles `cu` and `du` are added and stay one series `role="gnb"` | `roleCpuTime` |
| `ocloud_telemetry_rapl_last_sample_timestamp_seconds` | gauge, Unix s | `node` | Wall time of the newest RAPL sample | none |
| `ocloud_telemetry_sampler_errors_total` | counter | `node` | Errors that the sampling loops report | none |
| `ocloud_telemetry_info` | gauge, always 1 | `node`, `version`, `clock_source` | `/healthz` version and `CLOCK_SOURCE` | none |

A report for a window is the increase of a counter, for example `sum by (node, socket) (increase(ocloud_telemetry_rapl_energy_joules_total{domain="package"}[1m]))` for `ECnodePackage` (TD8). A RAPL read that fails is not an error in `sampler_errors_total`: the next sample covers the time, as in `/window`.

## 10. References

- Collectors: `agent/collectors/`. Prometheus exposition: `agent/api/metrics.py`, tests `tests/test_metrics.py`. InfluxDB names: [influx-shipper.md](../3-operations/influx-shipper.md), section 6.
- Specifications: [standards.md](../1-overview/standards.md).
