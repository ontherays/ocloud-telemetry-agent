# Project state

**Purpose:** what exists and works now, where it runs, and what is unknown.
**Status:** 2026-12-14, after round R0 (merged) and its follow-up (in review). Facts only. Plans are in [plan.md](plan.md), bugs in [tracker.md](../tracker.md).

**V** means verified in the code or by a command on 2026-12-14. **R** means recorded in an older document of this repository, not checked again. No lab host was contacted in R0.

## 1. Summary

The agent measures CPU and energy on a StarlingX node that runs a gNB. It writes one folder of CSV and JSON files per run. A shipper copies the runs to InfluxDB. No O2 interface and no Prometheus endpoint exist yet.

## 2. Repository state

| Item | Value | |
|---|---|---|
| `main` | `6dfbd35`, with all R0 work | V |
| `origin/main` | Same commit as `main` before this follow-up | V |
| `bmwlab/main` | `fa9e35c`. It has 5 commits that `main` lacks: `8817b80` removes the sideloader comparison, and 4 commits of 2026-11-19 change the old guides and add `LICENSE` and `NOTICE`. | V |
| Branch `port-lab-doc-updates` | From `main`. It holds the guide improvements of the lab copy, and `NOTICE`. In review. | V |
| Agent version | 0.1.0 (`pyproject.toml:3`) | V |
| Licence | Apache-2.0, copyright holder NTUST (`LICENSE`, `NOTICE`) | V |
| Tests | `python3 -m tests.test_correctness` passes. `tools/test_classify.sh`: 7 pass. | V |

## 3. Components

| Component | State | Where it runs | |
|---|---|---|---|
| Collectors: cpuidle, procstat, rapl, threads, perf, redfish, topology, cpufreq, numa, uncore, health (11) | In the code | gNB node | V |
| Role model (`GNB_ROLES`) and role CPU per socket | In the code, tested with recorded process names | gNB node | V |
| Role model on a deployed split gNB | Not run by 2026-09-04 | - | R |
| Run folder, manifest, completeness check | In the code | gNB node | V |
| REST API, port 5010 | In the code, no authentication | gNB node | V |
| `once` mode | In the code | gNB node | V |
| DaemonSet in namespace `ocloud-telemetry`, fixed to joule | Manifest exists. Live state unknown. | joule | V |
| Capture scripts | Monolithic conditions only | joule | V |
| Run viewer (`toolview/`), pandas loader (`analysis/`) | In the code | any host with run files | V |
| InfluxDB shipper | Set up as a service. Live state unknown. | galileo | R |
| PM dictionary | Proposal, version 0.1.0 | - | V |
| O2 performance data model (`o2/`) | Data model only, no service | - | V |
| Prometheus, `o2ims-perf` adapter, StarlingX application | Do not exist | - | V |

## 4. Energy source

| Fact | |
|---|---|
| The agent reads `/sys/class/powercap/intel-rapl:*/energy_uj` only, with no direct MSR read for energy. | V |
| Each domain is keyed by its sysfs folder. The socket comes from the folder index. | V |
| A counter wrap is corrected with `max_energy_range_uj`. | V |
| joule has the domains package and DRAM per socket. It has no core, uncore or platform domain. | R |
| Platform power comes from Redfish, read on another host. | R |

## 5. Environment

| Item | joule | kepler |
|---|---|---|
| Role | gNB node, all results so far | Second gNB node, agent not installed |
| StarlingX | 24.09, `oran-o2` 24.09-25 (R) | unknown |
| Kernel | 6.6.0-1-rt-amd64 (R) | unknown |
| CPUs | 32, isolated odd CPUs 3 to 31 (R) | unknown |
| Sockets | DU on socket 1, control on socket 0 (R) | unknown |
| OCUDU DPDK cores | odd CPUs 3 to 31 (R) | odd CPUs 3 to 31 (R) |
| Fronthaul VF | `0000:ca:01.3` (V, code default) | `0000:ca:11.2` (R) |

Addresses and paths are in [lab-parameters.md](../3-operations/lab-parameters.md).

## 6. Results so far

| Result | Source |
|---|---|
| Energy ladders for OCUDU and OAI monolithic, and for the OCUDU split (July 2026) | [findings.md](../4-reports/findings.md) |
| Platform facts, method rules and standards findings | [findings-ledger.md](../4-reports/findings-ledger.md) |
| August 2026 campaign: the split runs recorded the O1 sidecar, not the DU. The energy values are not affected. | [osc-contribution.md](osc-contribution.md), section 11.2 |
| In the same 30 s window, OCUDU runs had 6 samples and OAI runs had 29. | [osc-contribution.md](osc-contribution.md), section 10.6 |

## 7. Unknown

| Unknown | Tracked in |
|---|---|
| The agent that runs on joule now, and the user of port 5010 | tracker, section 3 |
| CPU layout, fronthaul interface and PTP settings of kepler | tracker, section 3 |
| Unit and file names of the shipper on galileo | tracker, section 3 |
| O2ims specification version for the adapter | TD10 in [design.md](design.md) |

## 8. Change log

| Date (UTC) | Change |
|---|---|
| 2026-12-14 | First version. R0: split work committed, docs restructured, decisions and tracker recorded. |
| 2026-12-14 | R0 follow-up: the lab guide improvements of 2026-11-19 moved into the operations documents. `NOTICE` added. |

## 9. References

- [architecture.md](architecture.md), [design.md](design.md), [plan.md](plan.md), [tracker.md](../tracker.md).
