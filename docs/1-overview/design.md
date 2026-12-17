# Design decisions

**Purpose:** every design decision of this repository, with its reason.
**Status:** current on 2026-12-14. New decisions get the next TD number. Numbers are never used again.

The data paths of the decisions, as calls between the components, are in [architecture.md](architecture.md), section 10.

## 1. Status values

| Status | Meaning |
|---|---|
| Agreed | Ravi agreed to it. The code can still be missing: see [plan.md](plan.md). |
| Agreed (historic) | An older design decision that the code implements. |
| Proposed | A recommendation. Ravi has not decided. |
| Open | Not decided, or an older design idea that the code does not implement. |
| Deferred | Decided not to do now. |
| Replaced by TD\<n\> | A later decision covers it. |

## 2. Decisions of the planning chat

| ID | Decision | Status | Date | Reason | Rejected alternatives |
|---|---|---|---|---|---|
| TD1 | This repository holds the O-Cloud side: the collector agent, the future O2ims Performance adapter, the StarlingX app packaging, the metrics catalog and the interface contract. Changes on the SMO side of O2 (the FOCOM performance client and route) go to the `o2-focom-nfo` repository. ETHOS changes go to the ETHOS repository. | Agreed | 2026-12-14 | It matches the O-RAN split between the SMO and the O-Cloud. A contribution to OSC needs a standalone Apache-2.0 repository. The agent must work without O2. It avoids conflicts with the sessions that commit to `o2-focom-nfo`. | A folder inside `o2-focom-nfo` |
| TD2 | Node and socket energy is O-Cloud infrastructure data. It goes to the SMO through O2ims (`O2ims_InfrastructurePerformance`) and FOCOM. O2dms (the Kubernetes native profile that our NFO uses) has no telemetry API. It gives only the deployment identity: the label `o2dms.nfDeploymentId`, its pods and their node. The energy of a deployment is the join of the two. | Agreed | 2026-12-14 | Energy belongs to the infrastructure. The deployment identity belongs to O2dms. | None recorded |
| TD3 | Attribution is RAPL energy per socket, with the DU isolated on its own socket (on joule: DU on socket 1, socket 0 for control). There is no CPU-share model. CNCF Kepler is only a comparison baseline. | Agreed | 2026-12-14 | The CPU-time ratio fails for vRAN. OAI DPDK threads poll at 100 % even when idle. OCUDU parks its cores in C1 at near 0 % and still draws high static power ([findings.md](../4-reports/findings.md), F6). The Kepler attribution guide itself lists C-state and P-state differences as a limitation. | Kepler as the main source |
| TD4 | The agent is packaged as a StarlingX system application (a FluxCD Helm app, like `oran-o2` and `power-metrics`). A host label enables it on a node. The active StarlingX controller manages it. It is not deployed through the NFO or O2dms. | Agreed | 2026-12-14 | The agent is infrastructure, not a network function. RAPL, `/proc` and cpuidle are local to each host, so the collector runs on each gNB node (joule and kepler). | Deployment through the NFO or O2dms |
| TD5 | The agent exports cumulative energy counters (joules, per socket and domain) and current values on a Prometheus `/metrics` endpoint. A Prometheus server inside the O-Cloud scrapes the agents over the cluster network (pull model). Consumers compute the increase over any window afterwards. | Agreed | 2026-12-14 | Any past window can be computed again. With the pull model, joule does not need a route to the SMO. | None recorded |
| TD6 | "Trigger" means that a consumer chooses a time window. It does not start a capture. The agent measures all the time in a light mode (RAPL and `/proc` only). The detailed collectors (perf, uncore) are a lab control on the agent REST API, outside O2. | Agreed | 2026-12-14 | It follows from TD5: the counters always run. | None recorded |
| TD7 | The agent runs on platform cores, with the StarlingX label `app.starlingx.io/component: platform`. In light mode it does no MSR or perf read on the isolated DU CPUs. Package-level powercap reads from sysfs are allowed. | Agreed. The label pins the pod on joule: CPUs 0, 1, 4, 8 and 12 (2026-12-14). | 2026-12-14 | The StarlingX `power-metrics` documentation reports that perf and MSR reads can raise the scheduling latency (about 3 us on average, with spikes in the maximum). The CPU cost of the agent becomes part of the measured baseline. On joule a part of it lands on the DU socket, through CPU 1. | None recorded |
| TD8 | An `o2ims-perf` adapter is our own service on the O-Cloud side, beside StarlingX `oran-o2`. `oran-o2` is not modified. The adapter implements a subset of `O2ims_InfrastructurePerformance`: measurement definitions (from `pm-dictionary/`), virtual measurement jobs, and a report for a time window. Each report is a Prometheus `increase()` over the window, keyed by the O2ims `resourceId` of the host. | Agreed (direction) | 2026-12-14 | StarlingX 24.09 ships `oran-o2` 2.0.4, which has no performance API. A change to `oran-o2` is lost on upgrade. FOCOM is on the SMO side, so the specification does not place the service there. The pattern is the same as the `openshift-kni/oran-o2ims` proposal PR #5313 (virtual PM jobs over Prometheus or Thanos). | A patch of `oran-o2`; a performance service inside FOCOM; FM alarms only |
| TD9 | Join key: the agent resolves the pods on its own node to the label `o2dms.nfDeploymentId`. Each role and socket row then carries the deployment ID. | Proposed | 2026-12-14 | The agent already knows the role and the socket. The label is already on the pods. | Not rejected yet: ETHOS passes the ID in the `meta` of `/experiment/start`; the NFO adds the pod `nodeName` to its status |
| TD10 | The O2ims specification version for the adapter (v10 or v13). | Open | 2026-12-14 | The specification text must be read before R3. The older conformance statement of this repository cites v12 ([standards.md](standards.md), section 3). | - |
| TD11 | The place where Prometheus runs. Proposal: the StarlingX controllers, with persistent storage. | Replaced by TD67 | 2026-12-14 | - | - |
| TD12 | InfluxDB stays the analysis store for the full run detail. The shipper on galileo is kept and fixed, and gets kepler as a second source. R2 decides whether Prometheus feeds InfluxDB later. The run fields of ETHOS come only from `/window` (contract), never from InfluxDB. | Agreed | 2026-12-14 | Prometheus does not hold the detail of a run (threads, cores, C-states). ETHOS must have one source for its values. | Retire the shipper after the Prometheus path works (the proposal before) |
| TD13 | Threshold alarms through StarlingX FM wait until the O2ims alarm feed is fixed. | Deferred | 2026-12-14 | The feed has been silent since 2026-11-12. | - |
| TD14 | Tracking rule: a bug found outside the current task gets a tracker row. It is fixed only in a planned round, on its own branch. | Agreed | 2026-12-14 | It keeps each task small and each fix reviewable. | - |
| TD15 | The licence is Apache-2.0. The copyright holder is National Taiwan University of Science and Technology (NTUST). The `NOTICE` file names the holder. | Agreed | 2026-12-14 | OSC and the related repositories use Apache-2.0. The lab copy already had this `NOTICE` (2026-11-19). | None recorded |

## 3. Historic decisions that the code implements

Source: `docs/BLUEPRINT.md`, `docs/architecture.md`, `docs/ics.md` and `docs/split-support-plan.md`, all removed on 2026-12-14. Their full text is in git history (commit `d5df1ec`). The date is the date of the source document or, if it has none, of its first commit.

| ID | Decision | Status | Date | Reason | Evidence |
|---|---|---|---|---|---|
| TD16 | Read energy only from the powercap files in sysfs. Do not read energy from MSRs. | Agreed (historic) | 2026-07-18 | The kernel interface is stable and works on every stack. | `agent/collectors/rapl.py:30` |
| TD17 | Key each RAPL domain by its sysfs folder, not by its name. Correct a wraparound with `max_energy_range_uj`. Drop the sample if the range is unknown. | Agreed (historic) | 2026-07-18 | `dram` exists once per socket, so a name key loses one socket. The range is about 2^38, not 2^32. | `agent/collectors/rapl.py:63-68`, `:106-112` |
| TD18 | Measure the sampling window from midpoint to midpoint with the monotonic clock. Never assume it from `sleep`. | Agreed (historic) | 2026-07-18 | Reading 32 cores takes real time. | `agent/core/sampler.py:50-64` |
| TD19 | Use `hostPID: true` and direct file reads. Do not use `nsenter`. | Agreed (historic) | 2026-07-18 | The predecessor `cpu_service.py` used about 80 process starts per sample. That cost changed the measurement. | `deploy/daemonset.yaml:15-18` |
| TD20 | The run files are the authoritative record. They are append-only, one folder per run. InfluxDB is only a copy for dashboards. | Agreed (historic) | 2026-07-18 | No data is lost when a network path fails. The files stay readable without any service. | `agent/sinks/filesink.py:1-8` |
| TD21 | Archive the rendered gNB configuration with every run. | Replaced by TD65 | 2026-07-18 | Two deployments differed by about 10 W, and only the configuration explained it. | `agent/main.py:239`, `agent/core/run.py:43-51` |
| TD22 | Correlate samples by the monotonic offset from the run start, not by wall-clock time. | Agreed (historic) | 2026-07-18 | The `phc2sys` options changed once during the project. | `agent/core/run.py:37-38` |
| TD23 | The agent never links to, patches or reads the source of a RAN stack. The only RAN-specific input is configuration (`GNB_COMM`, `GNB_ROLES`). | Agreed (historic) | 2026-07-18 | The same tool then measures OCUDU and OAI. | `agent/config.py:24-34` |
| TD24 | All idle states count as idle. An idle counter that does not advance is marked stale and gives no busy value. | Agreed (historic) | 2026-07-18 | cpuidle counters advance only when a core leaves an idle state. | `agent/collectors/cpuidle.py:23`, `:71-93` |
| TD25 | The agent only observes. It generates no traffic and changes no host or cluster setting. | Agreed (historic) | 2026-07-20 | The measurement must not disturb the node. | `tools/run_campaign.sh:8-10`, `deploy/rbac.yaml` |
| TD26 | The process is the ground truth for "the gNB runs". The pod phase only adds context. | Agreed (historic) | 2026-07-20 | `kubectl` on joule uses a different context. A pod can show Running while its process is absent. | `tools/run_campaign.sh:105-111` |
| TD27 | Read Redfish from a host that reaches the BMC. Join its samples by `run_id`. | Agreed (historic) | 2026-07-18 | joule has no route to its own BMC. | `agent/collectors/redfish.py:7-9`, `tools/redfish_probe.py` |
| TD28 | perf and uncore are optional. A missing collector lowers the detail of a run but never stops it. | Agreed (historic) | 2026-07-18 | OAI holds the PMU ([findings.md](../4-reports/findings.md), F7). | `agent/core/sampler.py:38-46`, `agent/main.py:77-107` |
| TD29 | Take the memory bandwidth per socket from `perf --per-node`, not from the sysfs `cpumask`. | Agreed (historic) | 2026-07-20 | The `cpumask` names the reading CPU, not the socket of the memory controller. | `agent/collectors/uncore.py:81-118` |
| TD30 | Health checks run on a slow timer. Consumers poll them. They never stop a capture. | Agreed (historic) | 2026-07-19 | The agent does not need the address of a consumer. The cost stays outside the measurement. | `agent/collectors/health.py:3-5`, `agent/api/rest.py:48-52` |
| TD31 | A role is a set of processes with its own matchers. A monolithic gNB is the case with one role. There is no substring fallback: a name matches exactly, or after the 15-character cut of the kernel. | Agreed (historic) | 2026-09-02 | In the split campaign of 2026-08-27 the substring fallback followed the O1 sidecar, not the DU. | `agent/roles.py:45-206` |
| TD32 | A run gets a structural completeness verdict: the required tables hold data, and the sample count reaches a small minimum. A non-zero exit is optional (`--require-complete`). | Agreed (historic) | 2026-09-02 | One run had a manifest and no data, and it was counted as a run. | `agent/core/run.py:68-118` |
| TD33 | The `once` mode prints the run summary as JSON on stdout. All log lines go to stderr. The scripts read the run ID from stdout. | Agreed (historic) | 2026-09-02 | Choosing the newest folder by label returned the same run twice. | `agent/main.py:37-40`, `scripts/capture.sh:111-135` |
| TD34 | A controlled capture checks the state of the node before it starts, and stops on a mismatch. | Agreed (historic) | 2026-07-24 | Wrong labels caused one retracted finding. | `scripts/capture.sh:65-102` |
| TD35 | Capture at 1 s intervals for research. | Agreed (historic) | 2026-07-18 | The O2ims default is 300 s, which is too coarse for short traffic windows. | `agent/config.py:21` |
| TD36 | Write our own PM dictionary for the resource type `ocloud-node-odu-7.2x`. | Agreed (historic) | 2026-07-17 | The specification leaves the dictionary to the vendor, and none exists for this type. | `pm-dictionary/ocloud-du-pm-dictionary.json` |
| TD37 | Keep the O-Cloud metrics in their own InfluxDB bucket, separate from the RAN metrics. | Agreed (historic) | 2026-07-20 | The two data sets have different owners and schemas. | `influxDB/influx.py:22` in commit `74dd246` |

## 4. Historic ideas that the code does not implement

| ID | Idea | Status | Date | Reason | Note |
|---|---|---|---|---|---|
| TD38 | Build the Performance service as an extension of `pti-o2`. | Open, replaced by TD8 | 2026-07-18 | `oran-o2` has no Performance service. | TD8 rejects a patch of `oran-o2`. |
| TD39 | The rApp computes the energy efficiency KPI. It takes the energy from O2 and the data volume from O1. The 3GPP PEE measurements are not used for a containerised DU. | Open | 2026-07-18 | Neither interface has both values. PEE assumes a physical box with a sensor. | TD2 confirms the O2 part. |
| TD40 | Carry metrics that O-RAN does not name in the `extensions` field, in the group `PollModeWorkload`. Condense 1 s samples to average, minimum and maximum for O2 reports. | Open | 2026-07-18 | The report then stays inside the schema. | `o2/measurement_job.py:14-30` has only the data model. |
| TD41 | Deliver reports as files only, in a local format. | Open | 2026-07-18 | The specification does not define the report format. | Deviations D1 and D2 in [standards.md](standards.md). |
| TD42 | Run all OAI split functions (CU-CP, CU-UP, DU) on joule. Do not build a join across nodes. A declared role that is absent is always "missing". | Open | 2026-09-02 | One agent then sees every role, and the comparison with OCUDU keeps the same topology. | The agent already reports a missing role. The OAI split was not captured by 2026-09-04. |
| TD43 | In a split deployment, package-0 is a measurement, not a control. Reports join role, socket and watts, and show the watts that no role explains. | Open | 2026-09-02 | The CU-UP runs on socket 0 ([findings.md](../4-reports/findings.md), F14). | The scripts still call package-0 a control: TB24. |
| TD44 | Add split conditions `s0` to `s3` to the capture script. Use `agent.main roles --json` for the state check and a measured UE count for `s2` and `s3`. | Open | 2026-09-02 | Labels alone did not separate the states. | [plan.md](plan.md), section 6 |
| TD45 | Archive the achieved data rate (the iperf3 receiver output) with the run. Parse it only in `analysis/`. | Open | 2026-09-02 | The efficiency values then come from the run folder alone. | [plan.md](plan.md), section 6 |
| TD46 | Run perf and uncore on their own schedule, with their own measured window. | Agreed | 2026-12-14 | They blocked the sample loop of the older agent. | TB1 |
| TD47 | Pin the agent to a fixed platform core and record its own CPU cost. | Open | 2026-09-02 | On joule its cost can land on both sockets: see TD7. | TD7 covers the DaemonSet. TB29 covers the scripts. |
| TD48 | Extend the manifest: RAPL power limits, turbo state, idle-state settings per core, and a fingerprint of the thread placement. | Open | 2026-09-02 | A changed power limit leaves no trace today. | TB28 |

## 5. Decisions of round R1a (telemetry contract)

The contract is in [telemetry-contract.md](../2-interfaces/telemetry-contract.md).

| ID | Decision | Status | Date | Reason | Rejected alternatives |
|---|---|---|---|---|---|
| TD49 | ETHOS uses the agent REST API as the first backend. It changes to FOCOM and O2ims later (R5). Each run records the backend that it used. | Agreed | 2026-12-14 | The agent is reachable from ETHOS now. The O2 path needs R2 to R4. | Wait for the O2 path |
| TD50 | The agent catalog is the list of telemetry types. ETHOS serves it to the console and adds the availability. The console keeps no list. | Agreed | 2026-12-14 | One list cannot disagree with itself. | None recorded |
| TD51 | The first delivery has light types only. The detailed types (perf, uncore) need a choice for each run (R1b). They are never available for OAI. | Agreed | 2026-12-14 | OAI O1 holds the PMU (ETHOS D12). | None recorded |
| TD52 | The Telemetry session builds the agent and the contract. The Main session builds the ETHOS part. The Console session builds the console part. The last two start after their current configuration management (CM) step. | Agreed | 2026-12-14 | Each repository has one session that commits to it. | None recorded |
| TD53 | The user interface shows groups. The contract uses measurement IDs. | Agreed | 2026-12-14 | Groups are easy to choose. IDs are exact and stable. | None recorded |
| TD54 | The agent answers a window query: the energy between two times, without a start or a stop call. It keeps 6 h in memory. The coverage limit is 0.95. `/healthz` returns the agent time. ETHOS measures the clock offset before each query and shifts the window. ETHOS flags the window if the offset is more than 0.5 s in either direction. | Agreed | 2026-12-14 | ETHOS then gets the energy of the exact traffic window. This corrects ETHOS GAP-22 by design. It uses the same idea as TD5 and TD6. | The mean of a whole capture, as today |
| TD55 | kepler gets the same deployment form as joule for now: a systemd service on port 5010. | Replaced by TD58 | 2026-12-14 | TD58 covers both nodes. | - |
| TD56 | One condition vocabulary for the labels, the scripts and ETHOS: `A_no_gnb`, `B_gnb_noUE`, `C_ue_noTraffic`, `D_iperf`, and `S1_cu_only` for a split. Stack, deployment and rate are separate fields. This settles TB4. | Agreed | 2026-12-14 | ETHOS already uses the first four names, so its archive does not change. | The names of `run_campaign.sh`: there, C means iperf |
| TD57 | The agent REST API needs a bearer token on every route except `/healthz`. The token is in a file that only root can read, or in a Kubernetes Secret. The temporary switch `AUTH_REQUIRED` is true by default. Ravi sets it to false on a node only until ETHOS sends the token. Plain HTTP is allowed only in the closed lab network. | Agreed | 2026-12-14 | A POST starts a write as root on the node (TB11). | No authentication |
| TD58 | joule and kepler run the agent as one DaemonSet with `hostNetwork` on port 5010. The label `ocloud-telemetry=enabled` selects the nodes. The controller manages it. Fallback: a versioned host release with a systemd unit. | Agreed | 2026-12-14 | One object serves both nodes, and ETHOS reaches both in the same way. | See [agent-module-design.md](agent-module-design.md), section 10 |
| TD59 | The in-run baseline on a held gNB is `C_ue_noTraffic` only in version 1. `B_gnb_noUE` through airplane mode can come later. | Agreed | 2026-12-14 | The UE is attached on a held gNB. | - |
| TD60 | The `/metrics` endpoint stays in R2. | Agreed | 2026-12-14 | `/window` covers the need of ETHOS. | `/metrics` in R1b |
| TD61 | Run retention on the node is a safety net for the `/var` volume of StarlingX, not a way to save space. Defaults: `RUNS_MAX_MB=2048` and `RUNS_COMPRESS_AFTER_DAYS=30`. Above the limit, the oldest archives are deleted first, then the oldest closed runs. Starting value on joule and kepler: `RUNS_COMPRESS_AFTER_DAYS=0`, until the mirror on galileo holds every old joule run. An active run, a run younger than 7 days and a foreign file are never touched. 0 turns a limit off. Each action is in the log and in `/health`. | Agreed | 2026-12-14 | A full `/var` stops platform services (assumed). On joule, 122 runs use 17 MB, so the limit is far away. | A clean-up job outside the agent |

## 6. Decisions of 2026-12-15 (ETHOS IDs and the shipper)

Facts behind these rows: the read-only study of the ETHOS code at commit `1742dcc` (2026-12-15). ETHOS reads `ocloud_power` by the tag `run_id` (`execution/telemetry_reader.py:262-268`). It sends `meta` with its own `run_id` (`execution/capture_client.py:125-162`).

| ID | Decision | Status | Date | Reason | Rejected alternatives |
|---|---|---|---|---|---|
| TD62 | One agent capture for each ETHOS run, as the ETHOS capture client does. `/window` still gives the exact energy of each traffic window. | Agreed | 2026-12-15 | An ETHOS run is one traffic point. One capture keeps the run and its files one to one. | One archive for each deploy cycle (`multi-<job_id>`) |
| TD63 | InfluxDB tags: `run_id` stays the agent run ID. The shipper adds `ethos_run_id` and `job_id` from `meta.run_id` and `meta.job_id` of the manifest. A run without them gets no such tag. | Agreed | 2026-12-15 | Old data and the ETHOS reader keep working. Both tags map onto one agent run, so they add no series. | `run_id` holds the ETHOS ID, with `agent_run_id` for the agent |
| TD64 | Shipper tables: `ocloud_power`, thermal and the detailed tables (perf, frequency, C-state, memory bandwidth) when present. `ocloud_cpu` only when `meta.ship_cpu` is true. Never threads, roles, cpufreq or Redfish. | Agreed | 2026-12-15 | ETHOS reads only `ocloud_power`. CPU rows are about 85 to 89 % of the points of a light run on a 32-CPU node (assumed: the thermal zone count is unknown). | Ship all tables |
| TD65 | The agent archives no gNB configuration. ETHOS records its rendered configuration itself (`config_ref`, `config_hash`). The shipper still leaves `gnb-config.yml` out, and `analysis/load.py` still reads it, for the old runs. | Agreed | 2026-12-15 | No reader needs the copy. ETHOS reads only the flag `gnb_config_archived`, and a missing flag gives no warning (`execution/capture_client.py:406-411`). | Keep the archive with an empty `GNB_CONFIG_PATH` on each node |
| TD66 | No index file on the node. The manifest (`meta`) and the InfluxDB tags link an agent run to its ETHOS run. | Agreed | 2026-12-15 | The agent cuts the label to 40 characters in its run ID (`agent/core/run.py:134-137`), so the folder name cannot be the link. The manifest holds the full IDs. | An index file of agent and ETHOS IDs |

## 7. Decisions of 2026-12-16 (R2 and R6a, phase A)

Facts behind these rows: the phase A study of 2026-12-16 and Ravi's checks of the same day. The study read public StarlingX, Raritan and Dell documents, and ETHOS at `db599c5`. R6a adds platform power from the lab PDU (power distribution unit) for three levels of energy efficiency (EE): CPU, server and site.

| ID | Decision | Status | Date | Reason | Rejected alternatives |
|---|---|---|---|---|---|
| TD67 | Prometheus runs on the StarlingX controllers with a persistent volume of the storage class `general`. It scrapes the PDU collector on galileo at 192.168.206.200 later. | Agreed | 2026-12-16 | StarlingX 24.09 ships no Prometheus. The controllers reach galileo. TD5 and TD8 need Prometheus inside the O-Cloud. | Prometheus on galileo |
| TD68 | joule has no server power value ("server power not metered yet") until Ravi moves its active power supply to PDU outlet 3. No iDRAC source now. The iDRAC stays a later, optional cross-check. | Agreed | 2026-12-16 | The active supply of joule is on an unmetered wall socket. No new user is made on the BMC of joule. | iDRAC power as a fallback now |
| TD69 | The PDU collector polls every 5 s in the first week, then every 1 s. | Agreed | 2026-12-16 | The PDU is shared and CortexDC polls it too. The PDU measures each second, so 1 s is the useful limit. | 1 s from the start |
| TD70 | The StarlingX application keeps the image on `bmw.ece.ntust.edu.tw` with the pull secret `regcred`. | Agreed | 2026-12-16 | It works now and needs no change on the controller. | The StarlingX local registry |
| TD71 | The rsync mirror on galileo stays after the InfluxDB write of the shipper retires. | Agreed | 2026-12-16 | Node retention (TD61) removes old run folders. The mirror is their long-term copy. | Stop the shipper completely |
| TD72 | TB43: the token check is on for joule through the node settings now. The switch `AUTH_REQUIRED` leaves the code one week later. | Agreed | 2026-12-16 | ETHOS sends the token to joule and kepler. | Both steps at once |
| TD73 | Order of work: `contract-notes-and-joule-auth`, then `pdu-collector` (R6a). The R2 branches (`metrics-endpoint`, `starlingx-app-package`, `prometheus-in-ocloud`, `shipper-retirement`) come after the ETHOS and console rounds for R6a. | Agreed | 2026-12-16 | ETHOS and the console need the server and site levels first. | R2 before R6a |
| TD74 | Label rule: the server power minus the RAPL power is "rest of server (incl. power-supply loss)". | Agreed | 2026-12-16 | The PDU measures AC power at the wall, so it includes the loss of the power supply. | "Server non-CPU" |

## 8. Decisions of 2026-12-16 (PDU collector)

These rows build on TD67 to TD74 (section 7). They come from the phase A study of 2026-12-16 and the approval of Ravi on the same day.

| ID | Decision | Status | Date | Reason | Rejected alternatives |
|---|---|---|---|---|---|
| TD75 | A PDU collector on galileo, in Python 3.9 with the standard library only. It answers `/window` in the shape of the agent and `/metrics` with the prefix `ocloud_telemetry_pdu_`. It reuses `agent/window.py`, `agent/store.py` and `agent/api/auth.py`. | Agreed | 2026-12-16 | galileo reaches the PDU, the agents and the cluster network. ETHOS can read the server and RU power of each run at once. | Prometheus SNMP exporter (no window, no reasons, unscaled values) |
| TD76 | Read path: JSON-RPC over HTTPS with a view-only role, one session, one `performBulk` of `getReading` per poll. A code allowlist raises before a request for any other call. | Agreed | 2026-12-16 | Standard library only. The role and the allowlist both stop a write. | SNMPv3 (privacy needs a library, and the role limit on SET is not confirmed), Redfish (one request per outlet), Modbus (no authentication) |
| TD77 | The outlet map is configuration: `allowed_outlets` 1, 2, 3, 6, 12; a server has outlets, a state and a floor of 50 W; an RU has one outlet. An outlet outside the list stops the start. | Agreed | 2026-12-16 | Other teams' servers are on the same PDU. A typing error must not read or touch their outlets. | Outlets in code |
| TD78 | Window energy comes from the power samples (step integration). The PDU Wh counter is only a cross-check over gap-free spans. | Agreed | 2026-12-16 | 1 Wh is about 15 s of kepler at idle, too coarse for windows of 20 s. | The Wh counter for windows |
| TD79 | The collector listens on port 5020 at 192.168.8.35 and 192.168.206.200 only, and uses the agent token. | Agreed | 2026-12-16 | The KVM and, later, Prometheus reach these addresses. One token for ETHOS. Port 5011 is the trial port of the agent. | `0.0.0.0`; a second token |
| TD80 | TLS to the PDU uses certificate pinning: the SHA-256 fingerprint of the PDU certificate is a setting, compared on every connect before anything is sent. No certificate change on the PDU. No setting turns the check off. | Agreed | 2026-12-16 | The PDU is shared, so its certificate stays as it is (Ravi). A pin checks the PDU without a CA or a host name. | A new PDU certificate with the address; `verify_tls = false` |
| TD81 | The agent route `/metrics` (Prometheus text format 0.0.4, token required) serves five families: RAPL energy and role CPU time as counters since the start, the newest sample time, the sampler errors and an info gauge. It exports no power gauge. It refines TD5. | Agreed | 2026-12-17 | `rate()` and `increase()` give power and window energy at any scrape interval without a loss. A scrape reads kept totals only. | Power gauges from the agent (a scrape interval loses energy between scrapes) |

## 9. Decisions of 2026-12-17 (StarlingX application)

| ID | Decision | Status | Date | Reason | Rejected alternatives |
|---|---|---|---|---|---|
| TD82 | A Helm chart `charts/ocloud-telemetry-agent` makes the objects of `deploy/base`: the same DaemonSet, the same Namespace, and a ConfigMap from a settings map for each node. The token Secret stays outside (`existingSecret`). `deploy/base` stays the kubectl path until the move. A test keeps the lab values of both paths equal. | Agreed | 2026-12-17 | The StarlingX application needs a chart. An equal render keeps the move free of a change in behaviour. | A new chart with other objects |
| TD83 | The application `ocloud-telemetry` uses the FluxCD format of StarlingX 24.09, as in its metrics-server application: `metadata.yaml`, `fluxcd-manifests/`, the chart, an md5 checksum file, no Python plugin. The namespace is not a resource of the application, so a remove keeps the token Secret. The version is `24.09-1`, as the platform applications on the lab controller. The first move deletes the kubectl DaemonSet and ConfigMap, then applies the application. | Agreed (Ravi) | 2026-12-17 | No plugin keeps the package small. Lab values go in the static overrides, site changes in the user overrides. | A plugin wheel; the namespace inside the application |
| TD84 | The agent image repository on the lab registry is public, so the StarlingX application apply can pull it on the controller. The image holds no secret: the token is a Kubernetes Secret (checked 2026-12-17). The apply copies the image into `registry.local:9001`, and the pods pull it from there with `default-registry-key`. Check: [starlingx-app.md](../3-operations/starlingx-app.md), section 2. | Agreed (Ravi) | 2026-12-17 | The apply pulls the image on the controller without the namespace pull secret. | A pull secret for the controller pull |
| TD85 | The application sets `helm_repo: stx-platform` in `metadata.yaml`, as `oran-o2` does, because its HelmRepository points to `stx-platform`. It does not set `behavior.platform_managed_app`, `upgrades.auto_update` or `evaluate_reapply`: Ravi applies it, it does not ship with the platform, and it does not depend on `platform-integ-apps`. | Agreed (Ravi) | 2026-12-17 | Without the key, StarlingX published the chart to `helm_charts/starlingx` and the apply stalled ([starlingx-app.md](../3-operations/starlingx-app.md), section 2). | The platform-managed keys of `oran-o2` |

## 10. References

- O-RAN.WG6.TS.O2IMS-INTERFACE and the other specifications: [standards.md](standards.md).
- Code: `agent/`, `scripts/`, `tools/`, `influxDB/`, `pm-dictionary/`, `o2/`.
