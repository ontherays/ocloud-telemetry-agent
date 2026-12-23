# Plan

**Purpose:** the rounds of work, with their goal, done criteria and dependencies.
**Status:** current on 2026-12-20. R0, R1a, R1b, the kepler onboarding, R6a and R2 are merged and deployed. R2 has one open item: the old service unit on joule (section 3). R2b, the Prometheus part, is done: applied and verified on 2026-12-18 (TD12, TD90). The comparison month of R2b is open. R3 builds the O2ims performance API in a `pti-o2` fork (TD88). Its design ([o2ims-performance-design.md](o2ims-performance-design.md)) and TD10 are approved by Ravi on 2026-12-18, with his answers to the open questions. R3 is deployed since 2026-12-18 (design sections 11.1 and 11.2). R4, the FOCOM receiver (TD91), is done since 2026-12-19, except L8 (design section 11.4). R5, the ETHOS change to FOCOM, is live since 2026-12-19. Every part of the standard energy path is in use: agents and PDU collector, Prometheus, O2ims performance API, FOCOM, ETHOS. One production run and the 25 runs of the C1 repeat pilot used it (design section 11.5). The sweep controls, the Console view and agent `84e90e6` are live since 2026-12-20. The next steps are in section 2.1. The live status of each round is in [tracker.md](../tracker.md), section 1.

## 1. Round overview

```mermaid
flowchart LR
  R0["R0 docs and tracker"] --> R1a["R1a telemetry contract"]
  R1a --> R1b["R1b agent code"]
  R1b --> KO["kepler onboarding"]
  R1b --> EP["ETHOS part (Main session)"]
  EP --> CP["Console part (Console session)"]
  R1b --> R2["R2 StarlingX app and Prometheus"]
  KO --> R2
  R2 --> R2b["R2b Prometheus as the hub"]
  EP --> R2b
  R2b --> R3d["R3 design and TD10"]
  R3d --> R3["R3 O2ims performance API in pti-o2 fork"]
  R3 --> R4["R4 FOCOM client"]
  R4 --> R5["R5 ETHOS backend change to FOCOM"]
  CP --> R5
  R2 --> R6["R6 validation: RAPL, Redfish, power-metrics"]
  KO --> R6a["R6a PDU platform power"]
  R6a --> R2
```

## 2. Rounds

| Round | Repository | Goal | Branch name idea | Depends on |
|---|---|---|---|---|
| R0 | this repository | Save the split work. Set up the docs structure, the decisions, the plan and the tracker. | `split-role-support`, `docs-structure-and-plan` | - |
| R1a | this repository | Write the telemetry contract, the condition vocabulary and the measurement IDs. Correct the live state. Documents only. | `telemetry-contract-v1` | R0 merged |
| R1b | this repository | Build the agent part of the contract: see section 4 and [agent-module-design.md](agent-module-design.md). Two branches: the first has the contract items, TB1 and TB2. The second has the smaller fixes. | `window-query-and-catalog`, then a branch for the fixes | R1a merged |
| kepler onboarding | this repository, Ravi on the host | Install the agent on kepler in the form of TD58. | `kepler-onboarding` | R1b, TD58, the open checks for kepler |
| ETHOS part | ETHOS (Main session) | Build the ETHOS part of the contract: see section 5. | chosen by the Main session | R1b runs on joule, the current CM step of ETHOS is finished |
| Console part | console (Console session) | Build the console part of the contract: see section 5. | chosen by the Console session | ETHOS part, the current CM step of the console is finished |
| R2 | this repository | Package the agent as a StarlingX application. Add the `/metrics` endpoint. Run Prometheus in the O-Cloud. Move joule and kepler to the application. Decide whether Prometheus feeds InfluxDB (TD12). | `metrics-endpoint`, `starlingx-app-package` | R1b, kepler onboarding, TD11, the open checks for StarlingX |
| R2b | this repository (Telemetry session) and ETHOS (Main session) | Make Prometheus the telemetry hub (TD12, TD90). Keep 1 year of data. Scrape the agents every 1 s. Give ETHOS on the KVM access through NodePort 30909 with basic auth. ETHOS reads the CPU and server energy from Prometheus first, with `/window` as the last resort. The PDU collector gives each reading in `/metrics` its poll time, so the server power in Prometheus has the time of `/window`. | `prometheus-hub`, `pdu-poll-timestamps`, then an ETHOS branch | R2 |
| R3 design | this repository | Design the O2ims performance extension and record TD10, from the specification text. Documents only. | `o2ims-performance-design` | R2b |
| R3 | `pti-o2` fork, based on our running version 2.0.4 | Build the O2ims performance API 2.3.0 of v13 as an extension of `pti-o2`, backed by Prometheus (TD10, TD88), as in [o2ims-performance-design.md](o2ims-performance-design.md). Deploy it by `system application-update` of `oran-o2` to `24.09-25.perf1`: the shipped package with the fork image and one chart patch for the Prometheus password Secret (design sections 10 and 12.3). Add a second user `o2ims` in the Prometheus `web.yml` (TD90). | `performance-api` in `~/pti-o2-performance` | R2, R3 design (approved 2026-12-18) |
| R4 | `o2-focom-nfo`, `pti-o2` fork | Done on 2026-12-19, except L8 (TD91). Fork part: one build `24.09-25.perf2` with F1 to F8, one `application-update` ([o2ims-performance-design.md](o2ims-performance-design.md), section 10.12). FOCOM part: add the report receiver with the callback token, the subscription `focom-energy`, the store with 30 days, and the routes for the window energy and the status. The client subscribes on the performance routes of the fork, on the O2 endpoint that FOCOM already uses (NodePort 30205). The receiver stores the report samples, so that ETHOS can read the energy of a run window from FOCOM. Do the live checks L2 (samples against Prometheus) and L3 (energy against `/window`). Add a pointer line to this repository in its PROJECT-STATE. | `r4-fork-build` in the fork, `focom-performance-design` and `focom-performance-receiver` in `o2-focom-nfo` | R3 |
| R5 | ETHOS | Live on 2026-12-19 (ETHOS `9b257ee`). Make the FOCOM report the first source of the CPU and server energy. The source order becomes the FOCOM report, then Prometheus, then `/window` (TD12). ETHOS adopts the connected gap rule: a gap in the PDU connected state makes a server window not usable. Its suite reads the shared energy cases of `o2-focom-nfo` (`focom/tests/fixtures/energy_cases.json`). The wait limit for this source is 40 s, live since 2026-12-19 (ETHOS `5b2a4cb`). The 25 pilot runs used it, with no fallback. Decide the future of the shipper. The console and the plan block do not change. | ETHOS `main` | R4, ETHOS part |
| R6a | this repository | Add server and RU power from the lab PDU through a collector on galileo, for EE at the CPU, server and site level (TD67 to TD74). The ETHOS and console rounds for these levels follow. Then R2 (TD73). | `contract-notes-and-joule-auth`, `pdu-collector` | kepler onboarding, the view-only PDU user of Ravi |
| R6 | this repository | Write the validation report on the same runs: our agent RAPL against the BMC (Redfish) against StarlingX power-metrics (TD89, Proposed). CNCF Kepler stays optional. | `energy-validation-report` | R2, the preconditions of TD89 |

### 2.1 Next steps after the C1 repeat pilot

The pilot is done. The job is `j-20261219T161712Z` (2026-12-19, 16:17 to 17:35 UTC). It ran C1 (OAI CU and OAI DU, `oai-cudu`) on kepler with RU-B. It had 5 deployments, 5 DL loads and 25 runs, with no failure. The evidence is in `~/o2-evidence/2026-12-20-c1-repeat-pilot/`. The results are in `ravi-ethos-rApp-doc`, `docs/thesis/energy-efficiency-findings.md`, section 3.4.

| Step | Work | Place | State on 2026-12-20 |
|---|---|---|---|
| 1 | Energy policy for each job, load order with a seed, config hashes of the CU, the DU and the chart values on every run | ETHOS | Done, live in `7be0a69`. Live check on C1 only: `~/o2-evidence/2026-12-20-sweep-controls-live-check/` |
| 2 | View of the energy evidence, and the job form fields for the energy source and the load order | Console | Done, live in `e070d07` |
| 3 | Change the PDU polling to 1 s (TD69), with the fix of TB63. Repeat L2 and L3, with kept raw output | galileo, KVM | Done and live since 2026-12-20 14:15:44 UTC. L2 and L3 passed, and the energy ratio stayed from 0.99 to 1.01 ([pdu-collector.md](../3-operations/pdu-collector.md), section 6) |
| 4 | Deploy the agent image with the CU and DU roles and each idle state. Then run the second pilot, with longer windows at low load. It measures the cost of the capture options, with and without them | O-Cloud, ETHOS | Agent `84e90e6` is live through application `24.09-2`. The second pilot waits for step 3 |
| 5 | Run the sweep of the four pairings C1 to C4. It does not start before step 3 | ETHOS | Waits |
| 6 | Make the thesis figures | `ravi-ethos-rApp-doc` | Drawn from the pilot. The final ones wait for step 5 |
| 7 | Later: the meter cross-check (R6, TD89) | this repository | Later |

Task list of Ravi (T list), state on 2026-12-23:

| Task | State |
|---|---|
| T1, T2, T3, T4, T4a | Done |
| T5 | Dropped |
| T6 | Done: the 1 s change (step 3), live since 2026-12-20 |
| T7 | Done on 2026-12-21 |
| T8 | Done on 2026-12-21 to 2026-12-22 |
| T9 | Done on 2026-12-23 |

Decisions (Ravi, 2026-12-20):

- Gap rule: a gap is more than 15 s without a sample. It replaces the rule of 3 sample intervals in ETHOS and FOCOM.
- Reset rule: a counter reset inside a window refuses that level and flags the run (TB65).
- Both rules are live in ETHOS `1951afd` and FOCOM `3319884` (Ravi, 2026-12-20).
- Pairing names: C1 is OAI CU and OAI DU. C2 is OCUDU CU and OCUDU DU. C3 is OAI CU and OCUDU DU. C4 is OCUDU CU and OAI DU.
- The thesis leads with P_idle and k for each pairing, and with the power difference at equal achieved throughput. P_idle is the power at zero throughput from the linear fit, and k is the added energy for one more bit.
- EE total goes into the standard KPI table. It has the form of 3GPP TS 28.554 clause 6.7.1.1, with no claim of ETSI conformance. EE incremental goes into an appendix.
- Loads: 10, 25, 50, 100, 300, 600, 900 and 1300 Mbit/s.
- Repeats: 5 for each pairing. A pairing gets 10 when a primary metric has a 95 % half width above 5 %. The primary metrics are EE total and EE incremental at the server level, P_idle and k.
- If EE incremental at 100 and 300 Mbit/s stays wide, the repeat rule applies to it from 600 Mbit/s up. The thesis then states the wider intervals at low load.
- Each repeat is a new deployment. The load order is random for each repeat, with the seed stored in the plan. The pairings are interleaved over several days.
- DRAM is its own component. Figure E (cause of the flat power curve) stays. Figure F (power against PRB use) is dropped, because PRB use exists only through the O1 counter of the OAI DU.
- Sweeps use the policy `require_focom`. Thesis claims about pairings wait for step 5.
- The core thesis figures need no extra capture options. Figure E needs them.
- The RU power stays on the PDU collector and console path, outside O2ims.

## 3. Done criteria

**Evidence rule.** Every check saves its raw output under `~/o2-evidence/<date>-<short name>/` before its result goes into a document. The result in the document names that folder. The date is UTC. Remove each secret from the output before you save it.

| Round | Done when |
|---|---|
| R0 | Both branches exist. Every old document has a new home. The tracker is seeded. All document checks pass. |
| R1a | The contract, the condition table and the ID table are written. The decisions and the tracker are current. The document checks pass. |
| R1b | The energy of a window from `/window` equals the energy of the same window from the raw counters. A detailed collector does not change the number of RAPL samples. A request without a token is refused. No joule value is hard-coded. The TB rows of section 4 are fixed. Each other row with planned round R1b is fixed or has a written reason. The regression ladders in section 6.3 pass. |
| kepler onboarding | `/healthz` and `/catalog` on kepler answer from the ETHOS host. The node configuration has no joule value. |
| ETHOS part | A plan with the block fills the power fields and both KPI fields. A plan without the block has the same fingerprint and the same job steps as before. |
| Console part | The user can choose groups from the ETHOS catalog. The results page shows the fields of section 8 of the contract. |
| R2 | The application installs, updates and is removed from the active controller. The agent runs on joule and kepler on platform cores (met, V 2026-12-18: CPUs 0, 1, 4, 8, 12 on both nodes). The old form of TD58 is removed from both nodes (kepler met, V 2026-12-18; joule: the old unit is installed, inactive and disabled, Ravi decides). `/metrics` shows cumulative joules per socket and domain (met). Prometheus keeps the data after a restart (met with one restart, 2026-12-17; recorded in the session report; raw output not kept). The path from Prometheus to InfluxDB is decided (TD12, agreed 2026-12-18). |
| R2b | Prometheus keeps 365 days (`/api/v1/status/flags` shows `1y`). The agent job scrapes every 1 s. ETHOS on the KVM reaches Prometheus with basic auth, and a request without credentials gets 401 (these three met, V 2026-12-18). The ETHOS backend reads from Prometheus, with `/window` as the last resort, on live runs. One month of comparison data between Prometheus and `/window` exists. |
| R3 design | Done: Ravi approved the design and answered its open questions on 2026-12-18 (section 12 of the design). |
| R3 | The conformance table in [standards.md](standards.md) is correct for v13, API 2.3.0. A report for a window equals the Prometheus `increase()` for the same window. The tests of section 11 of the design pass. Regression: the FOCOM inventory and alarm paths still work after the `oran-o2` application update. Deployed 2026-12-18 (design sections 11.1 and 11.2): L1, L5 and the report delivery of L2 pass live. (1) The conformance table: done on 2026-12-19. (2) The report samples against a direct Prometheus query (L2), and (3) the recovery after a receiver stop of 2 minutes (L4): passed in R4 on 2026-12-19 (recorded in the session report; raw output not kept). (4) Done on 2026-12-19: TB56 and TB57 are corrected in `24.09-25.perf2`, and TB58 is deviation D7. |
| R4 | FOCOM receives and stores the reports, and returns the energy for a window and a resource. Its failure cases are tested. L2 passes: the report samples equal a direct Prometheus query of the same window. L3 passes: the energy of a run window from the report samples equals the Prometheus `increase()` and the `/window` value. L0 passes: the probe from `watcher` on a worker gives 200 and 401. The `o2api` pod runs on worker-0 or worker-1. L4 passes: after a FOCOM stop of 2 minutes, each sequence arrives once and in order. The callback refuses a request without the callback token. All met on 2026-12-19 (design section 11.4). L0 ran from worker-1. L3 used three idle windows on kepler: 60 s, 120 s and 300 s. The run windows followed with one run (section 11.5). L4 was one stop. L0, L2, L3 idle, L4 and the callback refusal (L6): recorded in the session report; raw output not kept. Open: L8, the size of the FOCOM store after 24 h. |
| R5 | An ETHOS run record holds the same fields as before, with the source `focom` in `energy_source` and `server_source`. The field `o2_telemetry_reports` leads back to the first and last report of each window; `o2_telemetry_ref` stays the agent run ID. Met on 2026-12-19 with one run, job `j-20261219T151558Z` (design section 11.5). The FOCOM wait limit is 40 s, live since 2026-12-19 (ETHOS `5b2a4cb`); 25 pilot runs used it with no fallback (design section 11.5). Open: the future of the shipper. |
| R6a | `/window` of the collector gives the kepler server power near 238 W at idle. Its integrated energy agrees with the PDU Wh counter within 1 % over one day. No call other than a read call reaches the PDU. The ratio to the Wh counter was 0.9996863 to 1.0000674 on four outlets in one period of 24 h (2026-12-16 to 2026-12-17; recorded in the session report; raw output not kept). |
| R6 | The report states the difference between the agent RAPL, Redfish and power-metrics for the same runs. If CNCF Kepler is used, it also states the difference between the Kepler attribution and the socket attribution. |

## 4. Agent code work (R1b)

| Item | Contract section | Tracker or decision |
|---|---|---|
| Cumulative energy counters in memory, at all times | 6.1 | TB1 |
| Detailed collectors on their own schedule | 6.1 | TB1, TD46 |
| Window query | 6.2 | TD54 |
| Measurements for each run. perf and uncore are off when no run asks for them. | 6.3 | TB40, TD51 |
| Catalog route | 4.1 | TD50 |
| Authentication | 6.4 | TB11, TD57 |
| Roles found again when a gNB starts after the agent | 6.1 | TB2 |
| Condition vocabulary in both scripts | 5 | TB4, TB42, TD56 |
| Shipper waits for the end of a run, and reads both nodes | - | TB38, TD12 |
| Run retention on the node | - | TD61 |
| Configuration for each node (joule and kepler) | - | [deployment-plan.md](deployment-plan.md), section 5 |

The other tracker rows with planned round R1b are smaller fixes. They go to the second branch.

## 5. Work in the other repositories

### 5.1 ETHOS part (Main session)

| Item | Contract section |
|---|---|
| Accept and check the plan block. Add it to the fingerprint only when it is present. | 2 |
| Serve `GET /telemetry/catalog` | 4.2 |
| Call the agent from the job and from the measurement on a held gNB | 7 |
| Set and verify the condition for each window | 7 |
| Send the token. Add `job_id` and `nf_deployment_id` to `meta`. | 6.3, 6.4 |
| Write the power fields from the window. Accept an in-run baseline in the KPI. | 8 |
| Make the KPI use the window value, not the mean of the capture in InfluxDB | 8, 11 |
| Replace the fixed rule "DU is on socket 1" | 8 |
| For kepler: set `agent_host` and the `energy_capture` value | 4.2 |

### 5.2 Console part (Console session)

| Item | Contract section |
|---|---|
| Show the groups of the ETHOS catalog, with the reason for each unavailable ID | 3, 4.2 |
| Put the plan block into the job and into the measurement on a held gNB | 2 |
| Hide the choice when ETHOS has no catalog route. An old ETHOS drops the block without a message. | 2 |
| Read `ee_kpi_incremental_mbit_per_w`, `ee_kpi_baseline_ref` and `o2_telemetry_ref` in the `Run` model | 8 |

## 6. Split measurement work (R1b)

The role model is in the code (TD31). The capture script still knows only the monolithic conditions (TB24). The remaining work comes from the split support plan of 2026-09-02.

### 6.1 Split conditions

Both stacks use the same conditions. The names below come from the split support plan. TD56 proposes the canonical names: see [telemetry-contract.md](../2-interfaces/telemetry-contract.md), section 5.

| Condition | Roles that must run | Roles that must be absent | Label | Extra check |
|---|---|---|---|---|
| `s0` | none | du, cu-up, cu-cp | `s0-<stack>-split-no-gnb` | - |
| `s1` | cu-up | du | `s1-<stack>-split-cu-only` | - |
| `s2` | cu-up, du | - | `s2-<stack>-split-cudu-noUE` | measured UE count = 0 |
| `s3` | cu-up, du | - | `s3-<stack>-split-cudu-ue-noTraffic` | measured UE count > 0 |
| `D` with a rate | cu-up, du | - | `D-<stack>-split-iperf-<rate>` | UE count > 0 and traffic confirmed |

The UE count comes from the gNB metrics, as in `tools/run_campaign.sh`. If the count is not available, the script stops. The manifest records the source of the count.

### 6.2 Work items

1. Read the state check from `agent.main roles --json`, so the script and the agent use the same matchers.
2. Check the process IDs before and after the three runs. A change makes the condition invalid.
3. Report package and DRAM watts per socket, with the difference from `s0`.
4. Add an analysis that joins role, socket and watts, and shows the watts that no role explains.
5. Keep the delivered-frequency data on OAI: use separate switches for frequency and memory bandwidth.
6. Archive one configuration per role, with a hash.

### 6.3 Regression gates

| Gate | Pass condition |
|---|---|
| OCUDU ladder A to D | It reproduces [findings.md](../4-reports/findings.md) within the documented spread (0.27 W or less). If it does not, stop. |
| OAI ladder A to D | Same |
| OCUDU split ladder | `roles.csv` puts cu-up on socket 0 and du on socket 1. The package-0 rise of F14 appears again. |
| OAI split ladder, all functions on joule | Three roles resolve. `s1` shows a measurable difference from `s0`. |
| Sampling overhead | Samples in 30 s do not drop. The baseline is 6 for OCUDU and 29 for OAI (2026-08-27). |

The gates need a deployed gNB. On 2026-09-02 no stack was deployed.

## 7. Checks before R3

| Check | State |
|---|---|
| 1. Confirm the running `oran-o2` version on StarlingX. | Done: application `oran-o2` 24.09-25, image `pti-o2imsdms` 2.0.4 (V, [standards.md](standards.md), section 2). |
| 2. Confirm whether performance types already exist in that version. | Done: 2.0.4 has no performance route. 2.2.0 to master only list job definitions from Elasticsearch, with no values (V, [standards.md](standards.md), section 2). |
| 3. Read the O2ims specification text and decide TD10. | Done: v13, API 2.3.0 (TD10, 2026-12-18). |
| 4. Read O2 GA&P clauses 3.9.5 and 3.9.8, which cover the PM dictionary and the semantic transformation. | Done: GA&P v12, 3.9 and 3.11 (TD10, 2026-12-18). |

The resource set is every mandatory route of v13 table 3.7.3-1, with NOTIFICATION delivery (TD10). Paths are in [o2ims-performance-design.md](o2ims-performance-design.md), section 4.

## 8. Later work

| Item | Note |
|---|---|
| Fixed DPDK core list for the DU | The thread placement changes between restarts today (`agent/collectors/threads.py:11-15`). This is a setting of the gNB, not of the agent. |
| UPI and AVX-512 counters | The code has them as a probe, off by default (`agent/config.py:49`). Switch them on during a load sweep. |
| Achieved data rate in the run folder | TD45. It makes Mbit/s per watt reproducible. |
| Split functions on several nodes | Not planned (TD42). It needs one run ID for all nodes and a common time base. |
| Telegraf relay from Prometheus into InfluxDB, and Grafana | For AI/ML and dashboards (TD12). |
| Removal of `/window` | Only after one month of comparison data, and only if Ravi still wants it then (TD12). |
| C-state residency, requested frequency, package temperature and uncore frequency in `/metrics` | Proposed, Ravi decides. The agent already reads the first three from sysfs. Uncore frequency comes from the `intel-uncore-frequency` sysfs files (kernel 6.6). No register reads. |

## 9. OSC contribution

The planning document is [osc-contribution.md](osc-contribution.md). It lists eight contribution candidates (U1 to U8) and five requests to the community (A1 to A5). It dates from 2026-09-04.

| Topic | Position on 2026-12-14, U3 on 2026-12-18 |
|---|---|
| Licence | Apache-2.0, copyright holder NTUST, `NOTICE` added (TD15). |
| U3, performance service | The extension of `pti-o2` is again the plan (TD88, 2026-12-18). TD8, our own adapter, is replaced and stays a fallback. |
| U4, role-aware collector | Ready for review after R1b. |
| U1 and U2, dictionary and conformance statement | TB14 is fixed and TD10 is decided (2026-12-18). The fork dictionary replaces the `pm-dictionary/` file when it is live (answer Q8 of the design). |

## 10. References

- Decisions: [design.md](design.md). Bugs: [tracker.md](../tracker.md). Deployment: [deployment-plan.md](deployment-plan.md).
- Split support plan of 2026-09-02: git history, commit `d5df1ec`, `docs/split-support-plan.md`.
