# Agent REST API

**Purpose:** the routes of the agent in `serve` mode.
**Status:** version 1, 2026-12-17, from `agent/api/server.py`. The route `/metrics` is on branch `metrics-endpoint`, not in an image yet. It is in use on joule since 2026-12-14. A smoke test from the KVM passed on that day.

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

- Code: `agent/api/server.py`, `agent/api/auth.py`, `agent/api/metrics.py`, `agent/service.py`, `agent/window.py`. Tests: `tests/test_api.py`, `tests/test_metrics.py`.
- Decisions TD50 to TD57 in [design.md](../1-overview/design.md). Modules: [agent-module-design.md](../1-overview/agent-module-design.md).
