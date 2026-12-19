# Telemetry contract, version 1

**Purpose:** the agreement between the testbed console, ETHOS and the telemetry agent for telemetry in a test run.
**Status:** version 1, 2026-12-14, changed on 2026-12-15: one capture for each ETHOS run (TD62), ETHOS IDs as InfluxDB tags (TD63, TD64), no configuration archive (TD65). The agent part is in use on joule and kepler: see [agent-rest-api.md](agent-rest-api.md). The ETHOS part is in use on kepler since 2026-12-15. Since 2026-12-19, ETHOS takes the CPU and server energy from FOCOM first (section 6.6).

ETHOS is the test application that runs the energy campaigns. Line references to ETHOS are for `ravi-ethos-rApp` at commit `5b4991e`, except in sections 6.3 and 6.6, which use commit `1742dcc`. Line references to the console are for `testbed-console` at commit `2340e8b`. ETHOS decisions (D) and gaps (GAP) are in `docs/DESIGN_DECISIONS.md` and `docs/review/gap-analysis.md` of `ravi-ethos-rApp-doc`. A TD number is a decision in [design.md](../1-overview/design.md). A TB number is a bug in [tracker.md](../tracker.md).

## 1. Parties and versions

| Party | Task in this contract | Session that builds it |
|---|---|---|
| Console | Shows the catalog by groups. Puts the plan block into the request. Shows the results. | Console session |
| ETHOS | Serves the catalog. Checks the plan block. Marks the windows. Asks the agent. Writes the run record. | Main session |
| Agent | Measures all the time. Answers a question about a window. Archives a run. | Telemetry session |

Version 1 uses the agent REST API as the backend. The later backend is FOCOM and O2ims (TD2, TD8, TD49).

**Backend rule:** a change of the backend does not change the console or the plan block. Each run records its backend in `o2_capture.backend`.

A change that breaks a field or a route of this document needs a new contract version.

## 2. Plan block

The block has the name `telemetry`. It is an optional part of two ETHOS requests:

- The job plan: `JobPlanIn` (`api/models.py:785-916`), for `/jobs/preview` and `/jobs`.
- The measurement on a held gNB: `SessionMeasureIn` (`api/models.py:943-989`), for `/sessions/{run_id}/measure` and its preview.

```json
"telemetry": {
  "measurements": ["energy.package", "cpu.role_socket"],
  "baseline": {"mode": "in_run", "condition": "B_gnb_noUE", "window_s": 30}
}
```

| Field | Type | Rule |
|---|---|---|
| `measurements` | list of measurement IDs | At least one ID. Each ID is in the catalog and is available. |
| `baseline` | `null` or an object | `null` means no baseline. Then ETHOS computes no incremental KPI. |
| `baseline.mode` | `in_run` or `run` | `in_run` measures a window in this job. `run` uses an older run. |
| `baseline.condition` | condition ID, only for `in_run` | `A_no_gnb`, `B_gnb_noUE` or `C_ue_noTraffic`: see the table below |
| `baseline.window_s` | integer, only for `in_run` | Length of the baseline window in seconds |
| `baseline.run_id` | ETHOS run ID, only for `run` | The run exists and has `pkg0_w` and `pkg1_w`. |

| Baseline condition | Job | Measurement on a held gNB |
|---|---|---|
| `A_no_gnb` | Yes, before the deploy | No: the gNB runs |
| `B_gnb_noUE` | Yes, after the deploy and before the attach | No: the UE is attached |
| `C_ue_noTraffic` | Yes, after the attach and before the first traffic | Yes (TD59) |

Rules:

1. No block means no telemetry. ETHOS then makes no call to the agent for the job.
2. A plan without the block keeps its fingerprint and its job steps exactly as today. The test `tests/test_job_without_cm_changes_nothing.py` and its fixture in ETHOS pin them. ETHOS leaves an absent block out of the stored plan, as it does for `cm_transport` (`api/models.py:910-916`).
3. ETHOS adds a present block to the fingerprint (`api/routers/jobs.py:427-453`). A confirmed preview then cannot start a job with different telemetry.
4. The block has no "detailed" flag. The mode is a property of each measurement in the catalog.
5. ETHOS never selects a baseline for the user (ETHOS D16).
6. ETHOS refuses an unknown field in the block, an unknown ID and an unavailable ID with 422 and a reason. Today ETHOS drops an unknown block without a message.

## 3. Measurement IDs

A measurement ID is lowercase, has a group and a name, and has a dot between them, for example `energy.package`. An ID never changes its meaning or its unit. A changed meaning gets a new ID.

The console shows the groups. The contract uses the IDs (TD53).

The list of all IDs is in [metrics-catalog.md](metrics-catalog.md), section 8. It gives the group, unit, scope, collector, mode, stack limit and PM dictionary name of each ID.

| Mode | Meaning | Use in version 1 |
|---|---|---|
| light | Makes no perf or MSR read on the isolated CPUs (TD7). It reads sysfs and `/proc`. The health check also uses standard system tools. | Always sampled, or sampled when an archive runs |
| detailed | Uses perf or uncore counters. | Only for an archived run that asks for it, and never for a configuration with an OAI function (TD51, ETHOS D12) |

The first delivery to ETHOS and the console has only light IDs.

## 4. Catalog

### 4.1 Agent route (in use on joule)

`GET /catalog` returns each ID and its state on this node now. `available` is `false` when the collector cannot run. `reason` then says why.

### 4.2 ETHOS route (in use)

`GET /telemetry/catalog?config_id=<config_id>` joins three facts:

| Fact | Source |
|---|---|
| State of each ID on the node | `GET /catalog` of the agent |
| The server has an agent | `agent_host` in `deployment/site_profiles.yaml`. The server is a field of `config_id`. |
| Stack rule | `pmu` in `validation/compatibility.yaml:121-135`: no detailed ID when an OAI function is in the configuration |

If the server has no agent, every ID is unavailable with that reason. If the agent does not answer, ETHOS says so. It does not show an old list as current.

Example for an OAI configuration on joule. The reason texts are examples.

```json
{
  "contract_version": 1,
  "server": "joule",
  "backend": "agent-rest-v1",
  "agent_reachable": true,
  "measurements": [
    {"id": "energy.package", "group": "energy", "unit": "J", "scope": "socket",
     "mode": "light", "window_query": true, "available": true, "reason": ""},
    {"id": "hw.ipc_mpki", "group": "hw", "unit": "ratio", "scope": "isolated CPUs",
     "mode": "detailed", "window_query": false, "available": false,
     "reason": "OAI uses the PMU itself"}
  ]
}
```

The console keeps no list of its own (TD50).

## 5. Condition vocabulary

This list is the only one for labels, scripts, ETHOS and windows (TD56). It keeps the four names that ETHOS uses today (`archive/provenance.py:112-118`), so no archived ETHOS run changes.

| ID | Meaning | Running processes | UE state | Traffic |
|---|---|---|---|---|
| `A_no_gnb` | Platform floor | No gNB function of any stack | none | none |
| `B_gnb_noUE` | Static cost of the gNB | All gNB functions of the deployment | none, checked | none |
| `C_ue_noTraffic` | Cost of an attached UE | All gNB functions of the deployment | attached, checked | none |
| `D_iperf` | Cost of traffic | All gNB functions of the deployment | attached | confirmed, with the offered rate in its own field |
| `S1_cu_only` | Static cost of the CU in a split | CU functions only, no DU | none | none |

`S1_cu_only` is for the split scripts (TB24). ETHOS does not have it, and version 1 does not use it as a baseline.

Three facts are not part of the condition. They have their own fields: the stack, the deployment (`monolithic` or `split`) and the offered rate.

### 5.1 Mapping of the older names

Since R1b branch 2, `scripts/capture.sh` and `tools/run_campaign.sh` write the canonical IDs. The line numbers in this table are those of commit `74dd246`. `scripts/analyze.sh` and the shipper apply the table when they read an older run.

| Source | Name today | Canonical ID | Note |
|---|---|---|---|
| `scripts/capture.sh:58-63` | `A`, label `A-<stack>-no-gnb` | `A_no_gnb` | Wrong for an OCUDU split that runs: the check sees only `gnb` (TB24) |
| | `B`, label `B-<stack>-noUE` | `B_gnb_noUE` | The operator confirms the UE state |
| | `C`, label `C-<stack>-ue-noTraffic` | `C_ue_noTraffic` | The operator confirms the UE state |
| | `D`, label `D-<stack>-iperf-<rate>` | `D_iperf` | The rate moves to its own field |
| `tools/run_campaign.sh:112-148` | `A-idle-no-gnb` | `A_no_gnb` | Same limit for a split |
| | `B-gnb-idle` | `B_gnb_noUE` | **Only if the UE count was 0.** The script also uses this label when the count is unknown (TB42). |
| | `B-ue-gnb-attached` | `C_ue_noTraffic` | The letter changes from B to C |
| | `C-iperf` | `D_iperf` | The letter changes from C to D. The rate is unknown. The UE count can be unknown. |
| | `STOP` | none | Not a condition: the script makes no run |
| ETHOS `archive/provenance.py:115-118` | `A_no_gnb`, `B_gnb_noUE`, `C_ue_noTraffic`, `D_iperf` | same | No change |
| InfluxDB tag `condition` | `A`, `B`, `C`, `D` | Read the label inside the `run_id` tag first | `C` has two meanings, and `B` can hide an attached UE (TB4) |
| | `TEST`, `ethos` (GAP-21) | none | Test data |
| Split plan (TD44, not built) | `s0` | `A_no_gnb`, deployment `split` | Measure it again in each session |
| | `s1` | `S1_cu_only` | - |
| | `s2` | `B_gnb_noUE`, deployment `split` | Needs a measured UE count of 0 |
| | `s3` | `C_ue_noTraffic`, deployment `split` | Needs a measured UE count above 0 |
| | split `D` | `D_iperf`, deployment `split` | - |

Rules for the mapping:

1. Do not rename old run folders or old InfluxDB points. Apply the table when you read them.
2. An old `B-gnb-idle` or `C-iperf` run keeps the note "UE state not verified".
3. A new run with an unknown UE state gets no condition. The script must stop.

### 5.2 Label

The label is `<condition ID>-<free text>`. The shipper takes the text before the first hyphen as the condition, after it maps the old names (`condition_of` in `influxDB/influx_ship.py`). A condition ID therefore never contains a hyphen.

ETHOS sends the label `<condition ID>-<ETHOS run_id>` (`execution/capture_client.py:117`). The agent keeps the first 40 characters of the label in its run ID (`agent/core/run.py:134-137`). The folder name therefore does not hold the full ETHOS run ID. The full IDs are in `meta`, in `manifest.json` (TD66). A reader takes the ETHOS run ID only from `meta.run_id`, never from the label or the folder name.

## 6. Agent API version 1

**Built in R1b, in use on joule.** The module design is in [agent-module-design.md](../1-overview/agent-module-design.md).

### 6.1 Continuous sampling

The agent samples RAPL and the role CPU at all times, with or without an archived run. It keeps cumulative energy counters for each socket and domain in memory. It corrects a counter wrap before it adds the value.

Detailed collectors run on their own schedule. They do not stop the energy samples (TB1).

Retention: 6 hours (TD54). A restart of the agent clears the memory.

### 6.2 Window query

`GET /window?from=<unix s>&to=<unix s>&measurements=<id>,<id>`

A window needs no start and no stop call. Only an ID with `window_query` in the catalog is allowed. All other IDs are in the archive only.

```json
{
  "contract_version": 1,
  "node": "joule",
  "from": 1765000000.0,
  "to": 1765000030.0,
  "duration_s": 30.0,
  "energy": [
    {"id": "energy.package", "socket": 0, "domain": "package-0",
     "energy_j": "<J>", "mean_w": "<W>"},
    {"id": "energy.package", "socket": 1, "domain": "package-1",
     "energy_j": "<J>", "mean_w": "<W>"}
  ],
  "roles": [
    {"id": "cpu.role_socket", "role": "gnb", "socket": 1, "cpu_pct": "<percent of one CPU>"}
  ],
  "samples": "<count>",
  "coverage": "<0 to 1>",
  "quality": []
}
```

| Field | Meaning |
|---|---|
| `energy_j` | Energy in the covered part of the window |
| `mean_w` | `energy_j` divided by the covered time |
| `samples` | Number of RAPL samples in the window |
| `coverage` | Covered time divided by the window length. A gap between two samples longer than the limit of the agent is not covered. |
| `roles` | Mean CPU of each role on each socket. Present only if the request names `cpu.role_socket`. |

| Quality flag | Meaning |
|---|---|
| `low_coverage` | `coverage` is below 0.95 (TD54) |
| `low_role_coverage` | The coverage of the role CPU is below 0.95 |
| `short_window` | The window is too short for a good edge calculation |
| `clock_step` | The clock of the node changed inside the window |
| `role_changed` | A role process started or stopped inside the window |
| `role_missing` | A required role was not found |
| `detailed_active` | A detailed collector ran in the window |

| Error | Cause |
|---|---|
| 401 | No token, or a wrong token |
| 410 | `from` is older than the retention or older than the start of the agent memory |
| 422 | `to` is not after `from`, `to` is in the future, or an ID is unknown or not allowed |

The agent never returns 0 for a value that it did not measure. It leaves the row out and sets a flag.

### 6.3 Archived run

`POST /experiment/start` starts an archive in CSV files. It is also the only way to start a detailed collector.

One capture covers one ETHOS run, which is one traffic point (TD62).

```json
{
  "label": "D_iperf-20261214T0635Z-ocudu-mono_swphy_pega_samsung_o5gs_kepler-DL100M-168",
  "meta": {"run_id": "20261214T0635Z-ocudu-mono_swphy_pega_samsung_o5gs_kepler-DL100M-168",
           "job_id": "j-20261214T063337Z", "session_run_id": null, "nf_deployment_id": null,
           "condition": "D_iperf", "config_id": "ocudu-mono_swphy_pega_samsung_o5gs_kepler",
           "config_hash": "d20041df6d42", "campaign_id": null, "direction": "DL",
           "offered_mbps": 100.0, "stack": "OCUDU", "pmu_mode": "off", "enable_perf": false,
           "source": "ethos-rapp", "ship_cpu": false},
  "measurements": ["energy.package", "cpu.role_socket"]
}
```

The IDs in the example come from an ETHOS run record of 2026-12-14.

| `meta` key | Sent by ETHOS today | Use |
|---|---|---|
| `run_id`, `config_id`, `config_hash`, `campaign_id`, `direction`, `offered_mbps`, `condition`, `stack`, `pmu_mode`, `enable_perf`, `source`, `label` | Yes (`execution/capture_client.py:125-162`) | Stored in the manifest. `run_id` becomes the InfluxDB tag `ethos_run_id`. |
| `job_id` | No | Stored in the manifest. Becomes the InfluxDB tag `job_id`. |
| `session_run_id` | No | The session run of a held gNB. `null` otherwise. |
| `nf_deployment_id` | No | `null` when ETHOS did not deploy through O2dms (TD9) |
| `ship_cpu` | No | `true` ships `cpu.core_busy` rows to InfluxDB (TD64). The default is off. Only a run that Ravi chooses to observe sets it, for example `"meta": {"ship_cpu": true}` in the start body. ETHOS sends `false` or leaves it out. |

| Rule | Text |
|---|---|
| Success | 201 with `run_id`, `dir` and `measurements`. The agent archives no gNB configuration (TD65). ETHOS records its own (`config_ref`, `config_hash`). |
| Missing `measurements` | All available light IDs. No detailed ID. |
| `energy.package` and `cpu.core_busy` | Always archived, because the completeness check needs them (`agent/core/run.py:68-118`) |
| DRAM energy | Always archived, whatever the measurement list. `power.csv` is always written (`agent/core/archive.py:8`), and it holds a row for every RAPL domain, DRAM included. |
| `meta` | The agent stores it without change in `manifest.json` |
| 409, run active | Another archive is active. The agent has one archive at a time. |
| 409, PMU in use | The request names a detailed ID and the stack uses the PMU. The agent finds the processes from its configuration, not from `config_id` (TD23). |

`POST /experiment/stop` ends the run at once. It returns the content of `summary.json`, with `run_id`, as today. It does not wait for a running perf command. A stop without an active archive returns 409.

`GET /experiment/status` lists in `collectors` only the collectors that sample now. ETHOS reads this list to find an active PMU collector (`execution/agent_client.py:336-341`). An idle agent then no longer blocks an OAI capture.

### 6.4 Authentication

| Item | Rule |
|---|---|
| Method | `Authorization: Bearer <token>` on every route except `GET /healthz` |
| Place on the node | One file that only root can read |
| Place on the ETHOS host | The private environment of the ETHOS service |
| Output | No party prints, logs or returns the token |
| Change | Ravi creates and replaces the token on both hosts |

The switch `AUTH_REQUIRED` is true by default. ETHOS sends the token to joule and kepler. No node turns it off: joule has it on since 2026-12-16 (TD72, TB43). The transport is HTTP without TLS, so it is allowed only in the closed lab network.

### 6.5 Time

All times are Unix seconds in UTC. The agent states its clock source (`PTP`, `NTP` or `unknown`) in `GET /catalog` and in the manifest. PTP sets the clock of joule and kepler. The ETHOS host uses NTP (Ravi, 2026-12-14).

ETHOS measures the window times with its own clock. Before each window query it reads `ts` of `/healthz` and calculates the clock offset. It shifts the window by the offset and stores the offset. If the offset is more than 0.5 s in either direction, ETHOS adds the flag `clock_offset` (TD54).

### 6.6 InfluxDB

The shipper on galileo copies closed runs to the bucket `infra-telemetry`: see [influx-shipper.md](../3-operations/influx-shipper.md).

| Tag | Value |
|---|---|
| `run_id` | The agent run ID (TD63) |
| `node`, `condition` | The node name, and the condition ID from the label. ETHOS runs its baseline window inside the `D_iperf` capture, so the baseline seconds also carry `condition=D_iperf`. Use the window times of the run record to tell them apart. |
| `ethos_run_id`, `job_id` | `meta.run_id` and `meta.job_id`. A run without them has no such tag. |

| Table | Shipped |
|---|---|
| `power.csv`, `thermal.csv`, and the detailed tables when present | Always |
| `cores.csv` | Only with `meta.ship_cpu` true |
| `threads.csv`, `roles.csv`, `cpufreq.csv`, `redfish.csv` | Never |

ETHOS does not read the energy of a new run from InfluxDB. For the CPU and the server level it uses FOCOM first, then Prometheus, then `/window` (TD12). The RU energy always comes from the PDU collector `/window`. ETHOS reads InfluxDB only for an older run.

## 7. ETHOS flow

```mermaid
sequenceDiagram
    participant CO as Console
    participant ET as ETHOS
    participant AG as Agent
    participant TB as Testbed
    Note over AG: light sampling runs at all times
    CO->>ET: GET /telemetry/catalog
    ET->>AG: GET /catalog
    AG-->>ET: IDs with available and reason
    ET-->>CO: catalog for the config_id
    CO->>ET: POST /jobs with the telemetry block
    opt baseline A_no_gnb
        ET->>ET: verify the state, mark the baseline window
    end
    ET->>TB: deploy the gNB
    opt baseline B_gnb_noUE
        ET->>ET: verify the state, mark the baseline window
    end
    ET->>TB: attach the UE
    opt baseline C_ue_noTraffic
        ET->>ET: verify the state, mark the baseline window
    end
    opt in_run baseline
        ET->>AG: GET /healthz for the clock offset
        ET->>AG: GET /window for the baseline window
        AG-->>ET: energy and coverage
    end
    loop each traffic point (one ETHOS run)
        ET->>AG: POST /experiment/start (meta with the ETHOS IDs)
        AG-->>ET: agent run ID
        ET->>TB: run the traffic
        ET->>ET: t_traffic_start, t_traffic_end, traffic confirmed
        ET->>AG: GET /healthz for the clock offset
        ET->>AG: GET /window for the traffic window
        AG-->>ET: energy, roles and coverage
        ET->>AG: POST /experiment/stop (on every exit path)
        ET->>ET: write the run record
    end
    ET->>TB: detach the UE, remove the gNB
```

Rules:

1. One capture covers one ETHOS run, which is one traffic point (TD62). A repeat is a new ETHOS run, so it gets a new capture.
2. A baseline window needs no capture, because the agent samples all the time.
3. ETHOS stops the capture on every exit path: end, stop by the user, failure and restart of ETHOS. Without the stop, the next start gets 409.
4. A telemetry failure never fails the traffic measurement. ETHOS then leaves the power fields `null` and records the reason.
5. If the start returns 409 for an active run, ETHOS still asks for the windows. `agent_run_id` is then `null`.

**Condition for each window.** ETHOS sets the condition of a window, not of the archive. This solves the order problem of the state verifier. The check of `D_iperf` needs proof of traffic (`execution/state_verifier.py:638-661`), but today a capture must be verified before it starts (`execution/capture_client.py:378-392`).

| Window | Time of the verification | Condition |
|---|---|---|
| Baseline | Before the window opens | The condition of the plan block |
| Traffic point | After the traffic, with `traffic_confirmed` from the traffic run | `D_iperf` |

A window that fails the verification keeps its data, with `verified: false`. It is not used for a KPI.

## 8. Run record

The field names of ETHOS do not change (`archive/provenance.py:336-364`, `:499-507`).

| Field | Content in version 1 |
|---|---|
| `pkg0_w`, `pkg1_w` | `mean_w` of `package-0` and `package-1` over the traffic window, not over the whole capture (GAP-22). `null` if not measured or if the flag `low_coverage` is set. |
| `ee_kpi_total_mbit_per_w` | Achieved rate / (`pkg0_w` + `pkg1_w`) (ETHOS D16) |
| `ee_kpi_incremental_mbit_per_w` | Achieved rate / (`pkg0_w` + `pkg1_w` - power of both packages in the baseline). `null` without a baseline, or if the difference is not above 0 (`analysis/ee_kpi.py:162-171`). |
| `ee_kpi_baseline_ref` | The baseline run, as today. For an in-run baseline: `window:<condition>:<from>:<to>`. |
| `o2_telemetry_ref` | The agent run ID |
| `o2_telemetry_reports` | For each window, the O2ims subscription and the first and last report. Only when FOCOM gave a level |
| `energy_source`, `server_source` | The source of the CPU and the server level: `focom`, `prometheus` or `window` |
| `o2_capture` | See below |

A missing value is `null`, never 0 (ETHOS D2). DRAM energy is in `o2_capture` only. It is not in the KPI.

```json
"o2_capture": {
  "backend": "agent-rest-v1",
  "node": "joule",
  "agent_run_id": "<agent run ID>",
  "measurements": ["energy.package", "cpu.role_socket"],
  "windows": [
    {"kind": "baseline", "condition": "B_gnb_noUE", "from": "<unix s>", "to": "<unix s>",
     "verified": true, "energy": ["<rows of the window answer>"], "coverage": "<0 to 1>"},
    {"kind": "traffic", "condition": "D_iperf", "from": "<unix s>", "to": "<unix s>",
     "verified": true, "energy": ["<rows of the window answer>"], "coverage": "<0 to 1>"}
  ],
  "coverage": "<coverage of the traffic window>",
  "quality": ["<flags>"],
  "roles_by_socket": {"0": ["cu-up"], "1": ["du"]}
}
```

**Socket labels.** `package-0` and `package-1` are physical names. The role on each socket comes from the role rows of the agent, in `roles_by_socket`. A fixed rule "DU is on socket 1" is not allowed. ETHOS has that rule today (`execution/telemetry_reader.py:40-44`, GAP-23).

## 9. Mapping to O2ims

The O2ims path is in use since 2026-12-19. The specification text is the base of its design ([o2ims-performance-design.md](../1-overview/o2ims-performance-design.md)).

| Contract item | O2ims item |
|---|---|
| Server of `config_id` | `resourceScopeCriteria`, with the `resourceId` of the host |
| `measurements` | `measurementSelectionCriteria`, with the PM dictionary names |
| Window `from` and `to` | No field. A report covers 10 s, and FOCOM calculates the energy of the window from the stored samples |
| Reports of a window | `o2_telemetry_reports`: the subscription and the first and last report |
| Agent run ID in `o2_telemetry_ref` | No equal. It stays the agent run ID |
| `backend: "agent-rest-v1"` | Not changed. `energy_source` and `server_source` name the source |

Detailed IDs stay on the agent REST API (TD6).

## 10. Out of scope

- Redfish platform power: joule has no route to its BMC. The ID is reserved.
- Prometheus and the `/metrics` endpoint.
- The `o2ims-perf` adapter and the FOCOM client.
- `S1_cu_only` in ETHOS.
- A chart of live values in the console.

## 11. Open points

| # | Point | Tracked in |
|---|---|---|
| 1 | Form of the agent on joule and kepler: answered, one DaemonSet | TD58 (Agreed) |
| 2 | Remove the switch `AUTH_REQUIRED` after ETHOS sends the token | TB43 |
| 3 | Deployment ID: the agent finds it, or ETHOS sends it | TD9 (Proposed) |
| 4 | PMU owner in a mixed configuration of OAI and OCUDU functions. Until it is measured, one OAI function blocks all detailed IDs. | Tracker, section 3 |
| 5 | Settling time after the deploy or the attach before a baseline window opens | Tracker, section 3 |
| 6 | `t_traffic_start` is set before ETHOS starts the iperf server (`execution/iperf_runner.py:1182-1210`). The traffic window then has some seconds without traffic. | Tracker, section 5 (E4) |
| 7 | The ETHOS KPI reads InfluxDB before the run record (`o1/correlate.py:594-621`). It can replace the window value with the mean of the whole archive. | Tracker, section 5 (E9) |

## 12. References

- Agent: `agent/api/server.py`, `agent/service.py`, `agent/window.py`, `agent/catalog.py`.
- Scripts: `scripts/capture.sh`, `tools/run_campaign.sh`.
- ETHOS: `api/jobs.py:438-470`, `campaign/runner.py:978-1060`, `execution/capture_client.py`, `analysis/ee_kpi.py`.
- Console: `console/rapps/ethos/plan.py:243-262` (request), `console/rapps/ethos/models.py:499-600` (run record).
- Specifications: [standards.md](../1-overview/standards.md).
