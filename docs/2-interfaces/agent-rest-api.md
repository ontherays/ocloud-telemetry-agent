# Agent REST API

**Purpose:** the routes of the agent in `serve` mode.
**Status:** version 1, 2026-12-23, from `agent/api/server.py`. `/metrics` is live in agent `84e90e6`. The route `/runs/{agent_run_id}/cpu-summary` (section 7.2) is in agent `c15e209` and package `24.09-3`, not deployed.

The meaning of the values and flags is in [telemetry-contract.md](telemetry-contract.md), sections 3 and 6.

## 1. Access

| Item | Value |
|---|---|
| Port | `API_PORT`, default 5010 |
| Address | `API_HOST`, default all interfaces |
| Transport | HTTP, no TLS. Only for the closed lab network (TD57). |
| Authentication | Header `Authorization: Bearer <agent-token>` on every route except `/healthz`. A wrong or missing token gives 401. |
| Switch | `AUTH_REQUIRED`, default true. It is true on joule and kepler since 2026-12-16 (TB43). The switch leaves the code one week later (TD72). |
| Dependency | Python standard library only |

If the token is required and its file is missing or empty, the agent does not start.

## 2. Routes

| Method and path | Request | Success | Error |
|---|---|---|---|
| `GET /healthz` | - | 200 `{ok, ts, version, node, uptime_s, auth_required}` | - |
| `GET /catalog` | - | 200, section 3 | - |
| `GET /window` | Query: `from`, `to` (Unix seconds), `measurements` (IDs with commas) | 200, section 4 | 410 `{error, oldest}`, 422 `{error}` |
| `POST /experiment/start` | `{"label": "...", "meta": {...}, "measurements": [...]}`, all optional | 201 `{run_id, dir, measurements}` | 400, 409, 422 `{error}` |
| `POST /experiment/stop` | - | 200 with the content of `summary.json` | 409 if no run is active |
| `GET /experiment/status` | - | 200, section 6 | - |
| `GET /health` | - | 200, section 7 | 404 `{error, run_retention}` if health is off |
| `GET /metrics` | - | 200, Prometheus text format 0.0.4, section 7.1 | - |
| `GET /runs/{agent_run_id}/cpu-summary` | Query: `baseline_start`, `baseline_end`, `traffic_start`, `traffic_end` (Unix seconds) | 200, section 7.2 | 404, 409, 410, 422 `{error}` |

An unknown path gives 404. A wrong method gives 405. A request body of more than 64 KiB gives 413.

## 3. Catalog

| Field | Meaning |
|---|---|
| `contract_version`, `node`, `clock_source` | 1, the node name, and the setting `CLOCK_SOURCE` |
| `measurements[]` | `id`, `group`, `unit`, `scope`, `mode`, `window_query`, `available`, `reason` |

`available` is the state now. `reason` says why an ID is not available. The IDs are in [metrics-catalog.md](metrics-catalog.md), section 8.

## 4. Window

| Field | Meaning |
|---|---|
| `from`, `to`, `duration_s` | The window of the request |
| `energy[]` | `id`, `socket`, `domain`, `energy_j`, `mean_w` |
| `samples`, `coverage` | Number of energy samples, and the covered share of the window |
| `roles[]`, `role_coverage` | `id`, `role` (`cu` and `du`, or `gnb`), `socket`, `cpu_pct`, and the covered share |
| `quality[]` | `low_coverage`, `low_role_coverage`, `short_window`, `clock_step`, `role_changed`, `role_missing`, `detailed_active` |

`energy_j` is the energy of the covered time. `mean_w` is `energy_j` divided by the covered time.

| Error | Cause |
|---|---|
| 410 | `from` is before the oldest sample. `oldest` gives its time. |
| 422 | `to` is not after `from`, or is more than one interval in the future. Or an ID is missing, unknown, unavailable or has no window query. |

If `to` is the present time, the call waits for the next sample.

## 5. Start of a run

- Without `measurements`, the run gets every light ID that the node can give. perf and uncore stay off.
- With `measurements`, the run writes the tables of these IDs. It always writes `power.csv` and `cores.csv`, because the completeness check needs them.
- If `label` is missing, the agent uses `run`. The run ID holds the first 40 characters of the label.
- The agent stores `meta` without change in `manifest.json`. ETHOS puts its IDs there: see [telemetry-contract.md](telemetry-contract.md), section 6.3. The shipper turns `meta.run_id` and `meta.job_id` into InfluxDB tags, and `meta.ship_cpu` decides whether the CPU rows are shipped.
- The agent archives no gNB configuration (TD65).
- The manifest records the IDs, the collectors that ran and the version of the agent.

| Error | Cause |
|---|---|
| 400 | The body is not valid |
| 409 | A run is active. Or a detailed ID is refused, because the gNB uses the PMU or its stack is unknown. |
| 422 | An ID is unknown or not available on this node |

If an OAI gNB starts in a detailed run, the agent stops perf and uncore. The run continues, and `detailed_stopped` in the summary gives the reason.

## 6. Status

| Field | Meaning |
|---|---|
| `active` | A run is in progress |
| `run_id`, `label`, `offset_s`, `n_samples`, `measurements` | Values of the active run. `n_samples` counts the energy samples. |
| `collectors` | Collectors that sample now. perf and uncore are in this list only in a run that uses them. |
| `skipped` | Collectors that are off or not available, with the reason |
| `roles` | `resolved`, `missing`, `complete`, `churn`, `deployment` (`split` while two roles run, otherwise `monolithic`) |
| `health` | `true`, `false`, or `null` if health is off |

## 7. Health

| Field | Meaning |
|---|---|
| `ts_utc`, `ok`, `issues` | Time, overall verdict, list of faults |
| `ptp`, `time_offset`, `iptables`, `route`, `nic_vf` | One object for each check |
| `drift` | Change of firewall or routes since the first check |
| `run_retention` | State of the run retention. It does not change `ok`. |

| Field of `run_retention` | Meaning |
|---|---|
| `enabled`, `max_mb`, `compress_after_days` | The settings |
| `last_pass_utc` | Time of the last check of the run folder, or `null` before the first one |
| `used_mb`, `above_limit`, `runs`, `archives` | Result of the last check. Missing before the first one. |
| `actions[]` | The last 20 actions since the start of the agent: `t_utc`, `action` (`compressed`, `deleted` or `failed`), `run` |

The rules are in [run-a-measurement.md](../3-operations/run-a-measurement.md), section 11.

Possible `issues`: `ptp_out_of_sync`, `ptp4l_down`, `phc2sys_down`, `utc_offset_wrong`, `iptables_changed`, `route_changed`, `fh_link_down`, `vf_tx_drops`.

A check without its settings is skipped. If `ptp4l` gives no answer, `sync_ok` is `null`: the state is unknown, and it is not a fault. The result is cached for `HEALTH_INTERVAL` (120 s). Health never stops a run.

### 7.1 Metrics

`/metrics` needs the token, as the other routes (TD57). A scrape reads the totals that the samplers already keep (`agent/store.py`, `totals`). It reads no counter, so it adds no load to the 1 s sampling. The names and the PM dictionary names are in [metrics-catalog.md](metrics-catalog.md), section 9.

```
ocloud_telemetry_rapl_energy_joules_total{node="joule",socket="0",domain="package"} 812345.125
ocloud_telemetry_role_cpu_seconds_total{node="joule",socket="1",role="gnb"} 45120.4
ocloud_telemetry_info{node="joule",version="f345716",clock_source="PTP"} 1
```

The lines show the form, not captured values. Each family also has its `# HELP` and `# TYPE` lines.

### 7.2 CPU summary of a run

`GET /runs/{agent_run_id}/cpu-summary?baseline_start=&baseline_end=&traffic_start=&traffic_end=` gives a small CPU summary of one closed run, for ETHOS to store and the Console to show. The times are Unix seconds on the agent clock, as in `/window`. The route needs the token. It reads only the files of the run folder in `RUNS_DIR`: `manifest.json`, `cores.csv`, `roles.csv`, and `cpufreq.csv` and `threads.csv` when the run has them. It reads no counter and nothing from memory.

```json
{
  "agent_run_id": "...", "node": "kepler",
  "windows": {"baseline": [start, end], "traffic": [start, end]},
  "cores_per_package": {"0": 16, "1": 16},
  "isolated_cores": [3, 5, 7],
  "per_window": {"baseline": WINDOW, "traffic": WINDOW},
  "reason": null
}
WINDOW = {
  "samples": 60,
  "roles": {"gnb@1": 3.3348},
  "thread_groups": {"gnb@1": {"main_pool": 2.5843, "ru": 0.7328, "fh_poll": 0.0, "l1": 0.0, "other": 0.0177}},
  "top_threads": [{"name": "ru_txrx_#0", "role": "gnb", "socket": 1, "cores": 0.3668}],
  "packages": {"1": {"cores_over_5pct": 14.0, "cores_over_50pct": 1.0, "requested_freq_mhz_busy_cores": 3500.0}}
}
```

The example values are from one T8 run folder of 2026-12-22 (job `j-20261222T042825Z`), shortened.

| Field | Rule |
|---|---|
| Window | The samples whose interval [t - `elapsed_s`, t] lies in the window, with 1 ms of tolerance at each edge. t = `t0_epoch` + `t_offset_s` |
| `samples` | The number of core samples in the window |
| `roles` | Mean `cpu_pct` of each role and package in `roles.csv`, divided by 100: core-equivalents (1.0 = one core) |
| `thread_groups` | Mean CPU time of the threads of each role and package, summed by name prefix: `main_pool` (`main_pool*`), `ru` (`ru_*`), `fh_poll` (`fh_*`), `l1` (`L1_*`), `other`. A thread missing from a sample counts 0 |
| `top_threads` | The 10 thread names of each role with the most CPU time in the window. The threads of one name are summed |
| `cores_over_5pct`, `cores_over_50pct` | The number of cores of the package with a window mean busy above 5 % and above 50 %. The busy value is `idle_busy_pct`, or `ps_busy_pct` where the idle counter is stale |
| `requested_freq_mhz_busy_cores` | Mean `cur_freq_mhz` of the core samples above 5 % busy. `null` without `cpufreq.csv` or without a busy core |
| `cores_per_package`, `isolated_cores` | From `node.topology` and `node.isolated` of the manifest |
| `reason` | `null`, or the reasons joined by `; `: no `threads.csv`, no `cpufreq.csv`, no core or thread samples in a window |

Without thread data, `thread_groups` and `top_threads` are `null`, and the roles still come from `roles.csv`. The answer has no idle-state residency, because it is not reliable on isolated cores. The rules are those of the thesis pipeline (`ravi-ethos-rApp-doc`, `docs/thesis/analysis/capture.py` and `thread_group` in `analysis.py`).

| Error | Cause |
|---|---|
| 404 | No run folder with this name, or the name is not a run name |
| 409 | The run is still open: it has no `summary.json` |
| 410 | The run folder is archived as `.tar.gz` |
| 422 | A time is missing or not a number, a window does not end after its start, a window is longer than 1 hour, the folder has no `manifest.json`, `cores.csv` or `roles.csv`, or the answer is larger than 20 KB |

The same code runs on a copied run folder (Python 3.9 or later, from the repository root):

```bash
python3 -m agent.cpu_summary RUN_FOLDER --baseline START END --traffic START END   # Expected: the JSON answer of the route on stdout, exit code 0. On an error: one line on stderr, exit code 2
```

`agent_run_id` is then the folder name.

Validation on 2026-12-23: 308 T8 run folders of `~/o2-evidence/2026-12-21-t8-sweep/capture/runs/`, with the windows of `o2_capture.windows` in each run record. The pipeline functions `run_summary`, `package_metrics` and `thread_names` gave the reference values for each run and window.

| Field | Values compared | Largest difference |
|---|---|---|
| `samples` | 616 | 0 |
| `roles` | 1028 | 0.00005 |
| `cores_over_5pct`, `cores_over_50pct` | 1232 each | 0 |
| `requested_freq_mhz_busy_cores` | 1232 | 0.05 MHz |
| `thread_groups` | 5140 | 0.00005 |
| `top_threads` | 8852 | 0.00005 |

The differences come from the rounding of the answer: 4 decimals for core-equivalents, 1 for MHz. One run record has no traffic window and was not compared. The answers were 2525 to 4084 bytes.

## 8. Example

Set the address and the header once. The token stays in the file:

```bash
AGENT=http://<node-address>:5010
# (no output)
```

```bash
curl -s $AGENT/healthz
# {"ok": true, "ts": <unix s>, "version": "<commit>", "node": "joule", ...}
```

```bash
NOW=$(date +%s); curl -s -H "Authorization: Bearer $(cat <token-file>)" "$AGENT/window?from=$((NOW-60))&to=$NOW&measurements=energy.package,cpu.role_socket"
# {"contract_version": 1, "node": "joule", "energy": [...], "coverage": 1.0, "quality": [], ...}
```

```bash
curl -s -H "Authorization: Bearer $(cat <token-file>)" $AGENT/metrics | grep '^ocloud_telemetry_rapl'
# ocloud_telemetry_rapl_energy_joules_total{node="joule",socket="0",domain="package"} <joules>
```

```bash
curl -s -H "Authorization: Bearer $(cat <token-file>)" -X POST $AGENT/experiment/start -d '{"label": "test", "meta": {"stack": "OCUDU"}}'
# {"run_id": "<run_id>", "dir": "<run folder>", "measurements": [...]}
```

```bash
curl -s -H "Authorization: Bearer $(cat <token-file>)" -X POST $AGENT/experiment/stop
# {..., "run_id": "<run_id>", "n_samples": <n>, ...}
```

The expected output shows the form of the answers, not captured values.

## 9. References

- Code: `agent/api/server.py`, `agent/api/auth.py`, `agent/api/metrics.py`, `agent/service.py`, `agent/window.py`, `agent/cpu_summary.py`. Tests: `tests/test_api.py`, `tests/test_metrics.py`, `tests/test_cpu_summary.py`.
- Decisions TD50 to TD57 in [design.md](../1-overview/design.md). Modules: [agent-module-design.md](../1-overview/agent-module-design.md).
