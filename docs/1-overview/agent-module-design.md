# Agent module design

**Purpose:** the module structure, the threads and the interfaces of the agent that implements [telemetry contract version 1](../2-interfaces/telemetry-contract.md).
**Status:** in use on joule since 2026-12-14, as a DaemonSet. "Before" means the code at commit `fb6f44c`.

TD numbers are in [design.md](design.md). TB numbers are in [tracker.md](../tracker.md). RAPL is the energy counter of the CPU. The PMU is the counter hardware that perf reads.

## 1. Goals and limits

| Goal | Result |
|---|---|
| No gap in the energy data (TB1) | RAPL has its own thread. No other collector can block it. |
| Energy of any window, without a start call (TD54) | Cumulative counters stay in memory for 6 h |
| The gNB can start after the agent (TB2) | The agent looks for the role processes all the time |
| perf and uncore run only on request (TB40, TD51) | A separate thread, only during a run that asks for them |
| One list of measurements (TD50) | Each collector declares its own measurement IDs |

Limits: Python 3.9, standard library only, the same CSV files and columns, and the same request format that ETHOS sends today.

The API uses `http.server.ThreadingHTTPServer` of the standard library, in place of Flask. The tests thus run in `python:3.9-slim` without a network.

## 2. Module map

```mermaid
flowchart TD
  main["main.py<br/>commands serve, once, roles, health"] --> service["service.py<br/>start and stop of all parts"]
  config["config.py"] --> service
  service --> energy["sampling/energy.py<br/>RAPL loop"]
  service --> light["sampling/light.py<br/>light loop"]
  service --> detailed["sampling/detailed.py<br/>perf and uncore worker"]
  collectors["collectors/"] --> energy
  collectors --> light
  collectors --> detailed
  roles["roles.py"] --> light
  stack["stack.py<br/>stack rule"] --> service
  stack --> detailed
  energy --> store["store.py<br/>6 h in memory"]
  light --> store
  energy --> archive["core/archive.py<br/>CSV run"]
  light --> archive
  detailed --> archive
  store --> window["window.py"]
  collectors --> catalog["catalog.py"]
  window --> api["api/server.py, api/auth.py"]
  catalog --> api
  service --> api
```

| Module | Owns | Change |
|---|---|---|
| `config.py` | Reads the settings of one node. Holds no lab address, interface or PCI default. | The joule defaults are gone |
| `version.py` | The version text (section 8) | New |
| `collectors/` | One file per source. Declares measurement IDs and reads values. | One interface |
| `sampling/grid.py` | The tick times that all loops share | New |
| `sampling/energy.py`, `light.py`, `detailed.py` | One thread each | Replace `core/sampler.py` |
| `store.py` | Ring buffers of cumulative values, with wall time and monotonic time | New |
| `window.py` | The window calculation. Pure functions, no thread and no clock. | New |
| `catalog.py` | Joins the declarations with the state of this node | New |
| `stack.py` | Decides if a detailed ID is allowed (section 6) | New |
| `roles.py` | Finds the role processes. Keeps the times of role changes. | Restarts belong to one run |
| `core/rows.py` | Collector results to CSV rows. Pure functions. | From `main.py` |
| `core/archive.py` | One run: which samples it takes, its files, its summary | From `main.py` |
| `core/run.py`, `sinks/filesink.py` | Run folder, manifest, CSV schema | No change of the format |
| `service.py` | Wires the parts. Start and stop of a run. | From the class `Agent` in `main.py` |
| `api/server.py`, `api/auth.py` | Routes, errors, token check | Replace `api/rest.py` |

### 2.1 Collector interface

| Member | Meaning |
|---|---|
| `name` | Collector name, as today |
| `measurements` | List of declarations: ID, group, unit, scope, mode, window query (yes or no), CSV tables, PM dictionary name |
| `available()`, `unavailable_reason()` | Cheap check of this node. It never reads the PMU. |
| `static()` | Facts for the manifest, as today |
| `snapshot()`, `delta()` | Light collectors: raw values, and the difference of two snapshots. The sampling loop keeps the last snapshot. |
| `probe()`, `measure()` | Detailed collectors: one short PMU test, and one measured window |

perf is tested only at the start of a detailed run, after the stack rule and with a time limit (TB20, TB44).

## 3. Threads and timing

| Thread | Runs | Work for each tick of 1 s |
|---|---|---|
| Energy | Always | Reads the RAPL counters. Adds them to the store. Writes `power` rows if a run is active. |
| Light | Always | Role CPU, for the store. During a run also cores, threads, frequency and temperature. |
| Detailed | Only in a run with a detailed ID | perf, then three uncore windows, one after the other |
| API | One for each request | Reads the store. Never reads RAPL. |

Rules:

1. The ticks have a fixed grid. A late tick does not move the next tick.
2. The energy and light loops use the same grid. `t_offset_s` is the tick time, so `power` and `cores` rows still join on it.
3. Each tick is at the half of a UTC second. The CSV time has 1 s resolution, so two samples get different times (TB6).
4. A slow light tick is skipped. It has no effect on the energy loop.
5. The time of a RAPL sample is the middle of its read. `elapsed_s` stays a measured value.

```mermaid
sequenceDiagram
    participant EN as Energy thread
    participant LI as Light thread
    participant DE as Detailed thread
    participant ST as Store
    participant AR as CSV run
    Note over EN,DE: a run with a detailed ID is active
    EN->>ST: tick 1, cumulative joules
    LI->>ST: tick 1, cumulative role CPU
    DE->>DE: perf starts (1 s), then uncore (3 x 1 s)
    EN->>ST: tick 2, energy from tick 1 to tick 2
    EN->>AR: power rows of tick 2
    LI->>AR: cores and roles rows of tick 2
    EN->>ST: tick 3, energy from tick 2 to tick 3
    EN->>AR: power rows of tick 3
    EN->>ST: ticks 4 and 5, no gap
    DE->>AR: perf and uncore rows with their own window
```

Each energy interval starts where the last one ended. The sum of `joules` in `power.csv` is then the energy between the first and the last tick of the run. Before, perf and uncore ran after the energy window, in the same loop.

Effect on the data: an OCUDU run of 30 s had 6 power samples with perf on. It will have about 29 (calculated). The mean of `watts` then covers the whole run.

## 4. Store and window query

### 4.1 Store

| Series | Content of one entry |
|---|---|
| Energy | Wall time, monotonic time, cumulative microjoules of each RAPL domain, corrected for a counter wrap |
| Role CPU | Wall time, monotonic time, cumulative CPU seconds of each role on each socket |
| Events | Role started or stopped, detailed worker started or stopped |

The retention is 6 h, which is 21,600 entries at 1 s. The energy series with 4 domains needs about 1 MB (calculated: 6 values of 8 bytes for each entry). The store uses fixed arrays, so the memory does not grow. The store starts each counter at zero, as `/metrics` needs it in R2 ([deployment-plan.md](deployment-plan.md), section 6).

### 4.2 Window calculation

1. Check `from` and `to`. If `to` is newer than the last sample by one interval or less, wait for the next sample.
2. Convert both times to monotonic time with the clock pair of the nearest sample.
3. Find the samples around each edge. Calculate the counter value at the edge with a straight line between them.
4. Mark each pair of samples that is more than 3 intervals apart as a gap. A gap is not covered.
5. Add the energy of the covered parts. `mean_w` is this energy divided by the covered time.
6. `coverage` is the covered time divided by the window length. Below 0.95, set `low_coverage` (TD54).
7. Do the same for the role CPU.

| Flag | Set when |
|---|---|
| `low_coverage` | RAPL coverage is below 0.95 |
| `low_role_coverage` | Role coverage is below 0.95 |
| `short_window` | The window is shorter than 10 intervals. The error of the two edges is then large. |
| `clock_step` | The difference between wall time and monotonic time changed by more than 0.1 s inside the window |
| `role_changed`, `role_missing` | A role process changed, or no process was found |
| `detailed_active` | perf or uncore ran in the window |

A window that starts before the first sample gets the error 410. So the agent needs no flag for its own restart.

### 4.3 Clock rule (TD54)

ETHOS reads `/healthz` before each window query. The offset is the agent time minus the middle of the send time and the receive time. ETHOS adds the offset to `from` and `to`. If the offset is more than 0.5 s in either direction, ETHOS flags the window. Ravi measured 0.015 s between the ETHOS host and joule on 2026-12-14.

## 5. Routes of version 1

The routes, fields and errors are in [agent-rest-api.md](../2-interfaces/agent-rest-api.md).

### 5.1 Compatibility with ETHOS

ETHOS sends `label` and `meta` only (`RestAgentClient.start_capture` in `execution/agent_client.py`). That request starts a light run. ETHOS does not use the route `/health`.

| ETHOS reads | Result with the new agent |
|---|---|
| `collectors` before the start, to find an active PMU collector | perf and uncore are absent when no run uses them. ETHOS then no longer refuses an OAI capture. |
| `run_id`, `dir` | Same. `gnb_config_archived` is no longer in the answer (TD65). ETHOS then stores no value and gives no warning. |
| The summary of the stop call | Same fields. `n_samples` is now the number of energy samples. |

**One effect, accepted by Ravi on 2026-12-14:** an OCUDU capture from ETHOS has no perf data until ETHOS asks for a detailed ID. ETHOS then adds its warning that the PMU collectors are off. The manifest records which collectors ran.

`/snapshot` is gone. No code in this repository, ETHOS or the console used it (search of 2026-12-14). `/window` replaces it.

**Stop:** before, the stop call waited up to 8 s. Now it closes the files and answers at once. The result of a perf window that still runs is dropped. A late row cannot open a file again (TB8). `SIGTERM` also ends an active run with a summary.

## 6. Stack rule for detailed measurements

OAI uses the PMU for itself. A second perf user can block on an OAI node (findings F7).

| Source | Use |
|---|---|
| Process names on the node | Main source. `nr-softmodem` or `nr-cuup` means OAI. `gnb`, `odu`, `ocuup` or `ocucp` means OCUDU. |
| `meta.stack` of the request | Can only make the rule stricter. If it names OAI, the answer is 409. |
| `config_id` | Not used (TD23) |

| State | Detailed ID |
|---|---|
| An OAI process runs, or `meta.stack` names OAI | Refused, 409 |
| Only OCUDU processes run | Allowed |
| No gNB process, and `meta.stack` does not name OAI | Allowed |
| A role process runs, but its name is in neither list | Refused, 409, "stack unknown" |
| An OAI process starts during a detailed run | The worker stops before its next perf call. The run continues as a light run, and the summary says so. |

Both name lists are settings with these defaults (`PMU_OWNER_COMMS`, `PMU_SHARED_COMMS`). The check looks at all processes, not only at the configured roles.

## 7. Configuration for each node

Order: process environment, then node file, then the default of the code. All keys are in [deploy-daemonset.md](../3-operations/deploy-daemonset.md), section 6.

Lab values have no default in the code. A check without its settings is skipped. `scripts/capture.sh` uses `once` and sets both perf switches itself, so it needs no change.

| Topic | Form B: DaemonSet (chosen) | Form A: host release (fallback) |
|---|---|---|
| Node values | ConfigMap with the files `joule.env` and `kepler.env`, mounted as `NODE_CONFIG_DIR` | One `EnvironmentFile` in the same format |
| Node name | Downward API, `spec.nodeName` | In the file |
| Token | Secret, mounted as a read-only file | File that only root can read |

If `AUTH_REQUIRED` is true and the token file is missing or empty, the agent does not start. It prints the reason, never the token. The token comparison uses constant time.

Lab values stay in the manifests and in [lab-parameters.md](../3-operations/lab-parameters.md). The unknown kepler values stay empty, so their checks are skipped.

## 8. Version

The build writes the short commit hash into `agent/VERSION`. The image tag is the same hash. The agent reports it in `/healthz`, in the manifest and in its first log line. Without the file, the version is `unknown`.

## 9. Tests

The commands `python3 -m tests.test_correctness` and `python3 -m unittest discover -s tests -t .` run all tests. They pass on Python 3.12 (KVM) and in `python:3.9-slim`. `tests/fake_node.py` makes a node with growing RAPL files.

| Subject | Main tests |
|---|---|
| config | Order of the sources, empty values, no lab default |
| collectors | Each ID is declared once. The documented ID table and `/catalog` agree. |
| energy loop | A blocked detailed worker does not change the number of energy samples. Counter wrap. |
| store | Retention, order, fixed memory |
| window | Edges between samples, gap, coverage limit, wrap, clock step, sum of two windows equals the whole |
| roles | A gNB that starts after the agent is found. A restart sets a flag only in its own run. |
| stack rule | Each row of the state table in section 6 |
| API | Each status code, request of ETHOS today, token accepted and refused, no token in any output |
| archive | Golden test, see below |

**Golden test for the CSV files.** Fixed samples went through the code of commit `fb6f44c`. The result files are the fixture in `tests/fixtures/`. The new code writes the same bytes from the same samples, for all 11 tables.

One constructor call in `tests/test_correctness.py` now gives the PTP and fronthaul values, because they have no default. The expected results did not change.

## 10. Packaging

### 10.1 Registry facts

Read from the gNB charts and values in `o2-focom-nfo`, commit `b3079fc`, without `private/`.

| Fact | Value |
|---|---|
| Registry of the gNB images | `bmw.ece.ntust.edu.tw/ravi/`, for OCUDU, OAI and the O1 adapters |
| Other registries | `docker.io` (helper images), `registry.gitlab.com` and `registry.k8s.io` |
| Pull secret name | `regcred`, in 15 of the values and chart files. Some files for images from the same registry set no pull secret. |
| Agent image | `bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:<commit>` |

The agent image can use the same registry and project. A pull secret belongs to one namespace, so the namespace `ocloud-telemetry` needs its own copy of `regcred`.

### 10.2 Form B: DaemonSet on both nodes (TD58, agreed)

The content and the steps are in [deploy-daemonset.md](../3-operations/deploy-daemonset.md).

| Point | Result on the KVM, 2026-12-14 | Open on joule |
|---|---|---|
| RAPL files in the container | The KVM has no RAPL. The pod reads a second mount of `/sys`. | `/catalog` shows `energy.package` as available |
| `pmc` in the container | `ptp4l` cannot answer if only its socket file is mounted. With the host folder `/run/ocloud-telemetry` for the client socket, it answers (TB45). | `/health` shows a value in `master_offset_ns` |
| perf in the container | Works with only `PERFMON`, for generic events | Uncore events, and perf 6.12 with kernel 6.6 |
| `/proc` of other processes | Readable without `SYS_PTRACE` | - |
| Pod placement | - | CPU affinity of the pod |

### 10.3 Form A: versioned host release

A release is the folder `releases/<commit>` with the code and `agent/VERSION`. The link `current` points to one release. The systemd unit starts from `current` and reads one `EnvironmentFile`. A rollback moves the link back. Python 3.9.2, perf, `pmc` and `ip` are on both nodes (Ravi, 2026-12-14).

## 11. Migration on joule

```mermaid
flowchart LR
  T["Trial pod on port 5011<br/>old agent still runs"] --> C{"Checks pass?"}
  C -- no --> F["Remove the pod<br/>use form A"]
  C -- yes --> S["Ravi stops and disables<br/>the old systemd unit"]
  S --> N["DaemonSet on port 5010"]
  N --> V["Check from the ETHOS host"]
  V -- fails --> R["Remove the label from joule<br/>enable the old unit again"]
```

1. Both agents cannot use port 5010 together. The old unit must stop first.
2. "Disabled" matters: after a reboot, an enabled old unit takes the port again.
3. The rollback needs the old code folder on joule. Nobody changes or deletes it.
4. `AUTH_REQUIRED` is false in the running ConfigMap of joule until Ravi applies [deploy-daemonset.md](../3-operations/deploy-daemonset.md), section 6.1 (TB43). `deploy/base/nodes.yaml` no longer sets it.
5. ETHOS needs no change, because the address and the port stay the same.

### 11.1 Compatibility with the shipper

The shipper on galileo copies the run folder from joule with rsync. The folder path, the file names and the columns stay the same. The pod writes to the same host folder.

- The number of `power` points for an OCUDU run with perf rises from 6 to about 29 for each 30 s.
- The older shipper can cut a run short in InfluxDB if the run is active for more than one cycle (TB38). The shipper of branch 2 waits for `summary.json`. The agent writes this file last and in one step. The CSV files on joule are complete in both cases.

## 12. Rules for Python 3.9

- No `match` statement. No `X | Y` type at runtime.
- No function from Python 3.10 or later, for example `zip(strict=)`, `datetime.UTC`, `tomllib` or `dataclass(slots=True)`.
- `python:3.9-slim` compiles all files and runs the full suite.

## 13. References

- Code: `agent/`, `deploy/`, `tests/test_correctness.py`.
- ETHOS at commit `5b4991e`: `execution/agent_client.py`, `execution/capture_client.py`.
- [telemetry-contract.md](../2-interfaces/telemetry-contract.md), [host-service.md](../3-operations/host-service.md), [deployment-plan.md](deployment-plan.md).
