# Plan

**Purpose:** the rounds of work, with their goal, done criteria and dependencies.
**Status:** current on 2026-12-14. R0 is in review. The live status of each round is in [tracker.md](../tracker.md), section 1.

## 1. Round overview

```mermaid
flowchart LR
  R0["R0 docs and tracker"] --> R1["R1 agent fixes and /metrics"]
  R1 --> R2["R2 StarlingX app and Prometheus"]
  R2 --> R3["R3 o2ims-perf adapter"]
  R3 --> R4["R4 FOCOM client"]
  R4 --> R5["R5 ETHOS run fields"]
  R2 --> R6["R6 validation report"]
```

## 2. Rounds

| Round | Repository | Goal | Branch name idea | Depends on |
|---|---|---|---|---|
| R0 | this repository | Save the split work. Set up the docs structure, the decisions, the plan and the tracker. | `split-role-support`, `docs-structure-and-plan` | - |
| R1 | this repository | Correct the measurement bugs. Add cumulative counters and `/metrics`. Move the joule values to a configuration per node. Add REST authentication. | `energy-window-fixes`, `metrics-endpoint`, `node-config-and-auth` | R0 merged |
| R2 | this repository | Package the agent as a StarlingX application. Run Prometheus in the O-Cloud. Add kepler. Decide on the shipper (TD12). | `starlingx-app-package`, `kepler-onboarding` | R1, TD11, the open checks for kepler and StarlingX |
| R3 | this repository | Build the `o2ims-perf` adapter. | `o2ims-perf-adapter` | R2, TD10 settled from the specification text |
| R4 | `o2-focom-nfo` | Add the FOCOM performance client and its northbound route. Add a pointer line to this repository in its PROJECT-STATE. | `focom-performance-client` | R3 |
| R5 | ETHOS | Fill the run fields `pkg0_w`, `pkg1_w`, EE KPI and `o2_telemetry_ref` from the FOCOM report. | `energy-fields-from-focom` | R4 |
| R6 | this repository | Write the validation report: RAPL against Redfish, and a Kepler comparison on the same nodes. | `energy-validation-report` | R2 |

## 3. Done criteria

| Round | Done when |
|---|---|
| R0 | Both branches exist. Every old document has a new home. The tracker is seeded. All document checks pass. |
| R1 | Every tracker row with planned round R1 is fixed or has a written reason. The sum of the exported joules over a run equals the energy of the run. `/metrics` shows cumulative joules per socket and domain. No joule value is hard-coded. A REST request without credentials is refused. The regression ladders in section 4 pass. |
| R2 | The application installs, updates and is removed from the active controller. The agent runs on joule and kepler on platform cores. Prometheus keeps the data after a restart. TD12 is decided. |
| R3 | The conformance table in [standards.md](standards.md) is correct for the chosen version. A report for a window equals the Prometheus `increase()` for the same window. The four checks in section 5 are done. |
| R4 | FOCOM returns a report for a window and a resource. Its failure cases are tested. |
| R5 | An ETHOS run record holds the four fields, and the report ID leads back to the report. |
| R6 | The report states the difference between RAPL and Redfish, and between the Kepler attribution and the socket attribution, for the same runs. |

## 4. Split measurement work (R1)

The role model is in the code (TD31). The capture script still knows only the monolithic conditions (TB24). The remaining work comes from the split support plan of 2026-09-02.

### 4.1 Split conditions

Both stacks use the same conditions. The monolithic conditions A to D do not change.

| Condition | Roles that must run | Roles that must be absent | Label | Extra check |
|---|---|---|---|---|
| `s0` | none | du, cu-up, cu-cp | `s0-<stack>-split-no-gnb` | - |
| `s1` | cu-up | du | `s1-<stack>-split-cu-only` | - |
| `s2` | cu-up, du | - | `s2-<stack>-split-cudu-noUE` | measured UE count = 0 |
| `s3` | cu-up, du | - | `s3-<stack>-split-cudu-ue-noTraffic` | measured UE count > 0 |
| `D` with a rate | cu-up, du | - | `D-<stack>-split-iperf-<rate>` | UE count > 0 and traffic confirmed |

The UE count comes from the gNB metrics, as in `tools/run_campaign.sh`. If the count is not available, the script stops. The manifest records the source of the count.

### 4.2 Work items

1. Read the state check from `agent.main roles --json`, so the script and the agent use the same matchers.
2. Check the process IDs before and after the three runs. A change makes the condition invalid.
3. Report package and DRAM watts per socket, with the difference from `s0`.
4. Add an analysis that joins role, socket and watts, and shows the watts that no role explains.
5. Keep the delivered-frequency data on OAI: use separate switches for frequency and memory bandwidth.
6. Archive one configuration per role, with a hash.

### 4.3 Regression gates

| Gate | Pass condition |
|---|---|
| OCUDU ladder A to D | It reproduces [findings.md](../4-reports/findings.md) within the documented spread (0.27 W or less). If it does not, stop. |
| OAI ladder A to D | Same |
| OCUDU split ladder | `roles.csv` puts cu-up on socket 0 and du on socket 1. The package-0 rise of F14 appears again. |
| OAI split ladder, all functions on joule | Three roles resolve. `s1` shows a measurable difference from `s0`. |
| Sampling overhead | Samples in 30 s do not drop. The baseline is 6 for OCUDU and 29 for OAI (2026-08-27). |

The gates need a deployed gNB. On 2026-09-02 no stack was deployed.

## 5. Checks before R3

1. Confirm the running `oran-o2` version on StarlingX.
2. Confirm whether performance types already exist in that version.
3. Read the O2ims specification text and decide TD10.
4. Read O2 GA&P clauses 3.9.5 and 3.9.8, which cover the PM dictionary and the semantic transformation.

The first resource set is: create, list, read and delete a measurement job, and create a performance subscription with file delivery. Paths are in [standards.md](standards.md), section 3.

## 6. Later work

| Item | Note |
|---|---|
| Fixed DPDK core list for the DU | The thread placement changes between restarts today (`agent/collectors/threads.py:10-14`). This is a setting of the gNB, not of the agent. |
| UPI and AVX-512 counters | The code has them as a probe, off by default (`agent/config.py:49`). Switch them on during a load sweep. |
| Achieved data rate in the run folder | TD45. It makes Mbit/s per watt reproducible. |
| Split functions on several nodes | Not planned (TD42). It needs one run ID for all nodes and a common time base. |

## 7. OSC contribution

The planning document is [osc-contribution.md](osc-contribution.md). It lists eight contribution candidates (U1 to U8) and five requests to the community (A1 to A5). It dates from 2026-09-04.

| Topic | Position on 2026-12-14 |
|---|---|
| Licence | Apache-2.0 proposed (TD15). The NOTICE file and the copyright holder are open. |
| U3, performance service | The document proposes an extension of `pti-o2`. TD8 replaces this with our own adapter. The document needs an update before it goes to OSC. |
| U4, role-aware collector | Ready for review after R1. |
| U1 and U2, dictionary and conformance statement | Ready for review after TB14 is fixed and TD10 is decided. |

## 8. References

- Decisions: [design.md](design.md). Bugs: [tracker.md](../tracker.md). Deployment: [deployment-plan.md](deployment-plan.md).
- Split support plan of 2026-09-02: git history, commit `d5df1ec`, `docs/split-support-plan.md`.
