# Agent module design

**Purpose:** the module structure, the threads and the interfaces of the agent that implements [telemetry contract version 1](../2-interfaces/telemetry-contract.md).
**Status:** design of 2026-12-14, in review by Ravi. **No code exists yet.** The file and line references describe the code at commit `fb6f44c`.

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

**Flask goes away.** Today the API needs Flask (`agent/api/rest.py:13-20`). The new API uses `http.server.ThreadingHTTPServer` of the standard library. The tests can then run in `python:3.9-slim` without a network.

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
  energy --> archive["runs/archive.py<br/>CSV run"]
  light --> archive
  detailed --> archive
  store --> window["window.py"]
  collectors --> catalog["catalog.py"]
  window --> api["api/server.py, api/auth.py"]
  catalog --> api
  service --> api
```

| Module | Owns | State today |
|---|---|---|
| `config.py` | Reads the settings of one node. Holds no lab address, interface or PCI default. | Exists, has joule defaults |
| `version.py` | The version text (section 8) | New |
| `collectors/` | One file per source. Declares measurement IDs and reads values. | Exists, gets one interface |
| `sampling/grid.py` | The tick times that all loops share | New |
| `sampling/energy.py`, `light.py`, `detailed.py` | One thread each | Replace `core/sampler.py` |
| `store.py` | Ring buffers of cumulative values, with wall time and monotonic time | New |
| `window.py` | The window calculation. Pure functions, no thread and no clock. | New |
| `catalog.py` | Joins the declarations with the state of this node | New |
| `stack.py` | Decides if a detailed ID is allowed (section 6) | New |
| `roles.py` | Finds the role processes. Keeps the times of role changes. | Exists, small change |
| `runs/archive.py` | One run: routes rows to the files, checks completeness, writes the summary | From `main.py:156-307` |
| `core/run.py`, `sinks/filesink.py` | Run folder, manifest, CSV schema | No change of the format |
| `service.py` | Wires the parts. Start and stop of a run. | From the class `Agent` in `main.py` |
| `api/server.py`, `api/auth.py` | Routes, errors, token check | Replace `api/rest.py` |

### 2.1 Collector interface

| Member | Meaning |
|---|---|
| `name` | Collector name, as today |
| `measurements` | List of declarations: ID, group, unit, scope, mode, window query (yes or no), PM dictionary name |
| `available()`, `unavailable_reason()` | Cheap check of this node. It never reads the PMU. |
| `static()` | Facts for the manifest, as today |
| `sample()` | Values since the last call, with the measured time. The first call only sets the start point. |

`snapshot()` and `delta()` stay as the pure parts behind `sample()`. The existing tests use them.

Today, the start of the agent runs perf as a test (`collectors/perf.py:38-41`, `collectors/uncore.py:143-151`). It does this also when OAI owns the PMU (TB44). In the new design, perf is tested only at the start of a detailed run, after the stack rule, and with a time limit (TB20).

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

Each energy interval starts where the last one ended. The sum of `joules` in `power.csv` is then the energy between the first and the last tick of the run. Today perf and uncore run after the energy window, in the same loop (`core/sampler.py:74-85`).

Effect on the data: an OCUDU run of 30 s had 6 power samples with perf on. It will have about 29. The mean of `watts` then covers the whole run.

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
4. Mark each pair of samples that is more than 3 intervals apart as a gap (proposed). A gap is not covered.
5. Add the energy of the covered parts. `mean_w` is this energy divided by the covered time.
6. `coverage` is the covered time divided by the window length. Below 0.95, set `low_coverage` (TD54).
7. Do the same for the role CPU.

| Flag | Set when |
|---|---|
| `low_coverage` | RAPL coverage is below 0.95 |
| `low_role_coverage` | Role coverage is below 0.95 |
| `short_window` | The window is shorter than 10 intervals (proposed). The error of the two edges is then large. |
| `clock_step` | The difference between wall time and monotonic time changed by more than 0.1 s inside the window (proposed) |
| `role_changed`, `role_missing` | A role process changed, or no process was found |
| `detailed_active` | perf or uncore ran in the window |

A window that starts before the first sample gets the error 410. So the agent needs no flag for its own restart.

### 4.3 Clock rule (TD54)

ETHOS reads `/healthz` before each window query. The offset is the agent time minus the middle of the send time and the receive time. ETHOS adds the offset to `from` and `to`. If the offset is more than 0.5 s in either direction, ETHOS flags the window. Ravi measured 0.015 s between the ETHOS host and joule on 2026-12-14.

## 5. Routes of version 1

Every route except `/healthz` needs the token when `AUTH_REQUIRED` is true. A value in angle brackets is a placeholder.

| Route | Change for ETHOS today |
|---|---|
| `GET /healthz` | New fields. `ok` and `ts` stay. |
| `GET /catalog` | New |
| `GET /window` | New |
| `POST /experiment/start` | Same request works. `measurements` is optional. |
| `POST /experiment/stop` | Same answer, but faster |
| `GET /experiment/status` | Same fields. `collectors` lists only what samples now. |
| `GET /health` | Same answer. Not used by ETHOS. |
| `GET /snapshot` | Removed. No code in this repository or in the ETHOS agent client uses it. `/window` replaces it (TB21). |

```text
GET /healthz
200 {"ok": true, "ts": <unix s>, "version": "<commit>", "node": "joule",
     "uptime_s": <s>, "auth_required": true}
```

```text
GET /catalog
200 {"contract_version": 1, "node": "joule", "clock_source": "PTP",
     "measurements": [
       {"id": "energy.package", "group": "energy", "unit": "J", "scope": "socket",
        "mode": "light", "window_query": true, "available": true, "reason": ""},
       {"id": "hw.ipc_mpki", "group": "hw", "unit": "ratio", "scope": "isolated CPUs",
        "mode": "detailed", "window_query": false, "available": false,
        "reason": "OAI uses the PMU (process nr-softmodem)"}]}
```

```text
GET /window?from=<unix s>&to=<unix s>&measurements=energy.package,cpu.role_socket
200 the answer of contract section 6.2
410 {"error": "window starts before the oldest sample", "oldest": <unix s>}
422 {"error": "measurement cpu.core_busy has no window query"}
```

```text
POST /experiment/start
{"label": "D_iperf-<run_id>", "meta": {"stack": "OCUDU", "condition": "D_iperf"}}
201 {"run_id": "<agent run ID>", "dir": "<folder>", "gnb_config_archived": true,
     "measurements": ["energy.package", "energy.dram", "..."]}
409 {"error": "run <agent run ID> already active"}
409 {"error": "hw.ipc_mpki refused: OAI uses the PMU (process nr-softmodem)"}
```

```text
POST /experiment/stop
200 the content of summary.json, with run_id, n_samples, duration_s, completeness
409 {"error": "no active run"}
```

```text
GET /experiment/status
200 {"active": true, "run_id": "<agent run ID>", "label": "<label>", "offset_s": <s>,
     "n_samples": <n>, "collectors": ["rapl", "threads", "cpuidle", "..."],
     "skipped": {}, "roles": {}, "health": true}
```

### 5.1 Compatibility with ETHOS today

ETHOS sends `label` and `meta` only (`RestAgentClient.start_capture` in `execution/agent_client.py`). That request starts a light run.

| ETHOS reads | Result with the new agent |
|---|---|
| `collectors` before the start, to find an active PMU collector | perf and uncore are absent when no run uses them. ETHOS then no longer refuses an OAI capture. |
| `run_id`, `dir`, `gnb_config_archived` | Same |
| The summary of the stop call | Same fields. `n_samples` is now the number of energy samples. |

**One effect to accept:** an OCUDU capture that ETHOS starts today gets perf data. With the new agent it does not, until ETHOS asks for a detailed ID. ETHOS then adds its warning that the PMU collectors are off.

**Stop:** today the stop call waits up to 8 s (`main.py:291`). The new stop call ends a running perf command, closes the files and answers. A late row cannot open a file again (TB8).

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

Both name lists are settings with these defaults. The check looks at all processes, not only at the configured roles.

## 7. Configuration for each node

The keys keep their names of today where they exist. Order: process environment, then node file, then the default of the code.

| Key | Meaning | Default in the code |
|---|---|---|
| `NODE_NAME` | Node name in the API and the manifest | Host name |
| `NODE_CONFIG_DIR` | Folder with one file `<NODE_NAME>.env` | Empty: only the environment |
| `RUNS_DIR` | Run folder | `/mnt/debugging-logs/runs` |
| `GNB_COMM`, `GNB_ROLES`, `GNB_CONFIG_PATH` | Role processes and the gNB configuration | As today |
| `WATCH_PCI`, `FH_IFACE`, `FH_VF` | Fronthaul VF, parent port and VF index | Empty: the check is skipped |
| `PTP_SOCK`, `PTP_DOMAIN`, `CLOCK_SOURCE` | PTP instance and the clock source text | Empty: the check is skipped, `unknown` |
| `RETENTION_S`, `SAMPLE_INTERVAL` | Memory and tick | 21600, 1 |
| `ENABLE_PERF`, `ENABLE_UNCORE` | `serve`: a run can ask for them. `once`: they run, as today. | false (today: true) |
| `POWERCAP_ROOT` | Folder of the RAPL files | `/sys/class/powercap` |
| `API_HOST`, `API_PORT` | Listening address | All interfaces, 5010 |
| `AUTH_REQUIRED`, `AUTH_TOKEN_FILE` | Token check (TD57) | true, empty |

`scripts/capture.sh` uses `once` and sets both perf switches itself (`capture.sh:44-54`). It needs no change.

| Topic | Form B: DaemonSet | Form A: host release |
|---|---|---|
| Node values | ConfigMap with the files `joule.env` and `kepler.env`, mounted as `NODE_CONFIG_DIR` | One `EnvironmentFile` in the same format |
| Node name | Downward API, `spec.nodeName` | In the file |
| Token | Secret, mounted as a read-only file | File that only root can read |

If `AUTH_REQUIRED` is true and the token file is missing or empty, the agent does not start. It prints the reason, never the token. The token comparison uses constant time.

Lab values stay in the manifests and in [lab-parameters.md](../3-operations/lab-parameters.md). The unknown kepler values stay empty, so their checks are skipped.

## 8. Version

The build writes the short commit hash into `agent/VERSION`. The image tag is the same hash. The agent reports it in `/healthz`, in the manifest and in its first log line. Without the file, the version is `unknown`.

## 9. Test plan

All tests use `unittest` or the existing correctness suite, with a fake clock and fake files. They run on Python 3.12 (KVM) and in `python:3.9-slim`.

| Module | Main tests |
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

**Golden test for the CSV files.** Fixed input samples go through the code of commit `fb6f44c` once. The result files become the fixture. The new code must write the same bytes from the same samples, for all 11 tables. A second test compares file names and headers of a full run.

`tests/test_correctness.py` makes `HealthCollector` without a port and a VF. With empty defaults, its constructor calls need explicit values. The expected results do not change.

## 10. Packaging

### 10.1 Registry facts

Read from the gNB charts and values in `o2-focom-nfo`, commit `b3079fc`, without `private/`.

| Fact | Value |
|---|---|
| Registry of the gNB images | `bmw.ece.ntust.edu.tw/ravi/`, for OCUDU, OAI and the O1 adapters |
| Other registries | `docker.io` (helper images), `registry.gitlab.com` and `registry.k8s.io` |
| Pull secret name | `regcred`, in 15 of the values and chart files. Some files for images from the same registry set no pull secret. |
| Agent image today | `bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:0.1.0` in `deploy/daemonset.yaml:25`. It is unknown whether the image exists. |

The agent image can use the same registry and project. A pull secret belongs to one namespace, so the namespace `ocloud-telemetry` needs its own copy of `regcred`.

### 10.2 Form B: DaemonSet on both nodes (TD58)

| Item | Design |
|---|---|
| Image | Base `python:3.9-slim`, with perf, `pmc` (package linuxptp), `ip` (iproute2) and `pgrep` (procps) |
| Network | `hostNetwork`, port 5010. No Service object. |
| Nodes | `nodeSelector` with `ocloud-telemetry=enabled` |
| Placement | Label `app.starlingx.io/component: platform` (TD7, effect assumed) |
| Namespace | Pod security level `privileged` |
| Process view | `hostPID` |
| API access to Kubernetes | None. The account token is not mounted, and the cluster role goes away. |
| Capabilities | Drop all. Add `PERFMON`. `DAC_OVERRIDE` only if the run folder or the gNB configuration does not belong to root. |
| Files | Host `/sys` read-only, run folder read-write |

Points to prove on the node before the old agent stops:

| Point | Reason | Test |
|---|---|---|
| RAPL files in the container | A container runtime can hide the powercap folder (assumed). `POWERCAP_ROOT` then points to a second mount of `/sys`. | `/catalog` shows `energy.package` as available |
| `pmc` in the container | `ptp4l` answers to a socket path. Both sides must see the same path (assumed). | `/health` shows a PTP offset |
| perf in the container | The perf version of the image differs from the kernel of the node | One short detailed run on OCUDU |
| Pod placement | The effect of the platform label is assumed | CPU affinity of the pod |

### 10.3 Form A: versioned host release

A release is the folder `releases/<commit>` with the code and `agent/VERSION`. The link `current` points to one release. The systemd unit starts from `current` and reads one `EnvironmentFile`. A rollback moves the link back. Python 3.9.2, perf, `pmc` and `ip` are on both nodes (Ravi, 2026-12-14).

### 10.4 Recommendation

**Form B**, with form A as the fallback.

- One object serves both nodes, and the controller manages it.
- The registry and the pull secret are in use for the gNB images already.
- R2 can put the same image and manifests into the StarlingX application.

The risk of form B is the four points of section 10.2. A trial pod on port 5011 can prove them while the old agent still runs on port 5010. If RAPL fails there, use form A.

## 11. Migration on joule

```mermaid
flowchart LR
  T["Trial pod on port 5011<br/>old agent still runs"] --> C{"Checks pass?"}
  C -- no --> F["Remove the pod<br/>use form A"]
  C -- yes --> S["Ravi stops and disables<br/>the old systemd unit"]
  S --> N["DaemonSet on port 5010"]
  N --> V["Check from the ETHOS host"]
  V -- fails --> R["Delete the DaemonSet<br/>enable the old unit again"]
```

1. Both agents cannot use port 5010 together. The old unit must stop first.
2. "Disabled" matters: after a reboot, an enabled old unit takes the port again.
3. The rollback needs the old code folder on joule. Nobody changes or deletes it.
4. `AUTH_REQUIRED` is false on joule until ETHOS sends the token (TB43).
5. ETHOS needs no change, because the address and the port stay the same.

### 11.1 Compatibility with the shipper

The shipper on galileo copies the run folder from joule with rsync. The folder path, the file names and the columns stay the same. The pod writes to the same host folder.

- The number of `power` points for an OCUDU run with perf rises from 6 to about 29 for each 30 s.
- TB38 stays until the second branch of R1b: a run that is active for more than one shipper cycle can be cut short in InfluxDB. The CSV files on joule are complete.

## 12. Rules for Python 3.9

- No `match` statement. No `X | Y` type at runtime.
- No function from Python 3.10 or later, for example `zip(strict=)`, `datetime.UTC`, `tomllib` or `dataclass(slots=True)`.
- `python:3.9-slim` compiles all files and runs the full suite.

## 13. Questions for Ravi

| # | Question | Recommendation |
|---|---|---|
| 1 | Form B or form A (TD58)? | B |
| 2 | Trial pod on port 5011 before the old unit stops? | Yes |
| 3 | Remove `/snapshot`? | Yes |
| 4 | Accept that ETHOS captures of OCUDU have no perf data until ETHOS asks for it? | Yes |
| 5 | Refuse detailed IDs when the stack is unknown? | Yes |

## 14. References

- Code: `agent/`, `deploy/`, `tests/test_correctness.py`.
- ETHOS at commit `5b4991e`: `execution/agent_client.py`, `execution/capture_client.py`.
- [telemetry-contract.md](../2-interfaces/telemetry-contract.md), [host-service.md](../3-operations/host-service.md), [deployment-plan.md](deployment-plan.md).
