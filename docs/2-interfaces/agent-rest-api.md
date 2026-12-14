# Agent REST API

**Purpose:** the routes of the agent in `serve` mode.
**Status:** current on 2026-12-14, from `agent/api/rest.py`. Lab use only.

## 1. Access

| Item | Value |
|---|---|
| Port | `API_PORT`, default 5010. On joule the agent service owns this port (Ravi, 2026-12-14). |
| Address | `API_HOST`, default all interfaces |
| Transport | HTTP, no TLS |
| Authentication | **None.** Every host that reaches the port can start and stop a run. A start writes files on the host (TB11). |
| Dependency | Flask. The `once` mode does not need it. |

## 2. Routes

| Method and path | Request body | Success | Error |
|---|---|---|---|
| `GET /healthz` | - | 200 `{ok, ts}` | - |
| `GET /experiment/status` | - | 200, section 3 | - |
| `POST /experiment/start` | `{"label": "...", "meta": {...}}`, both optional | 201 `{run_id, dir, gnb_config_archived}` | 409 `{error}` if a run is active |
| `POST /experiment/stop` | - | 200 with the content of `summary.json` | 409 `{error}` if no run is active |
| `GET /health` | - | 200, section 4 | 404 `{error}` if health is off |
| `GET /snapshot` | - | 200 with one sample. The call takes about 6 s (TB21). | - |

If `label` is missing, the agent uses `run`. The agent stores `meta` without change in `manifest.json`.

## 3. Fields of the status response

| Field | Meaning |
|---|---|
| `active` | A run is in progress |
| `run_id`, `label`, `offset_s`, `n_samples` | Values of the active run |
| `collectors`, `skipped` | Active collectors, and skipped collectors with the reason |
| `roles` | `resolved`, `missing`, `complete`, `churn`, `deployment` |
| `health` | `true`, `false`, or `null` if health is off |

## 4. Fields of the health response

| Field | Meaning |
|---|---|
| `ts_utc`, `ok`, `issues` | Time, overall verdict, list of faults |
| `ptp`, `time_offset`, `iptables`, `route`, `nic_vf` | One object per check |
| `drift` | Change of firewall or routes since the first check |

Possible `issues`: `ptp_out_of_sync`, `ptp4l_down`, `phc2sys_down`, `utc_offset_wrong`, `iptables_changed`, `route_changed`, `fh_link_down`, `vf_tx_drops`.

The result is cached for `HEALTH_INTERVAL` (120 s). Health never stops a run.

## 5. Example

```bash
curl -X POST localhost:5010/experiment/start -H 'Content-Type: application/json' \
     -d '{"label":"D-ocudu-iperf-test","meta":{"stack":"ocudu","condition":"D"}}'
# {"dir": "<run folder>", "gnb_config_archived": true, "run_id": "<run_id>"}
```

```bash
curl localhost:5010/experiment/status
# {"active": true, "run_id": "<run_id>", ...}
```

```bash
curl -X POST localhost:5010/experiment/stop
# {"run_id": "<run_id>", "n_samples": <n>, ...}
```

```bash
curl localhost:5010/health
# {"ok": true, "issues": [], ...}
```

The commands come from the older README. They were not run in this docs round. The expected output comes from the code.

## 6. References

- Code: `agent/api/rest.py`, `agent/main.py:231-324`.
- Metrics: [metrics-catalog.md](metrics-catalog.md). Planned version 1 of this API: [telemetry-contract.md](telemetry-contract.md), section 6. Round: [plan.md](../1-overview/plan.md), R1b.
