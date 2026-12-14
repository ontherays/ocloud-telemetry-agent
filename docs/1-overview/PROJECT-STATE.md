# Project state

**Purpose:** what exists and works now, where it runs, and what is unknown.
**Status:** 2026-12-14, after the rounds R0 and R1a and branch 1 of R1b (merged). Branch 2 of R1b is built and waits for the merge and the deployment. Facts only. Plans are in [plan.md](plan.md), bugs in [tracker.md](../tracker.md).

**V** means verified in the code or by a command on 2026-12-14. **R** means recorded in an older document of this repository, not checked again. **L** means that Ravi read it on the live system on 2026-12-14.

## 1. Summary

The agent measures CPU and energy on a StarlingX node that runs a gNB. It runs on joule as a systemd service with older code. A new version is ready as a DaemonSet: it keeps 6 h of energy data in memory and answers window queries. The agent writes one folder of CSV and JSON files per run. A shipper copies the runs to InfluxDB. The new version compresses old runs and limits the size of the run folder. No O2 interface and no Prometheus endpoint exist yet.

## 2. Repository state

| Item | Value | |
|---|---|---|
| `main`, `origin/main` | `74dd246`, with branch 1 of R1b | V |
| `bmwlab/main` | `60fde13`, a merge of `main` into the lab branch. It still removes the sideloader comparison. | V |
| Branch `run-retention-and-shipper-fixes` | From `main`. It holds the run retention, the shipper fixes and the smaller agent fixes. Not merged. | V |
| Agent version | The short commit, written into the image at the build | V |
| Licence | Apache-2.0, copyright holder NTUST (`LICENSE`, `NOTICE`) | V |
| Tests | `python3 -m tests.test_correctness` passes, and 96 unit tests pass, on Python 3.12 and 3.9. One of them needs rsync and is skipped in the 3.9 image. `tools/test_classify.sh`: 9 pass. | V |

## 3. Components

| Component | State | Where it runs | |
|---|---|---|---|
| Collectors: cpuidle, procstat, rapl, threads, perf, redfish, topology, cpufreq, numa, uncore, health (11) | In the code | gNB node | V |
| Role model (`GNB_ROLES`) and role CPU per socket | In the code, tested with recorded process names | gNB node | V |
| Role model on a deployed split gNB | Not run by 2026-09-04 | - | R |
| Run folder, manifest, completeness check | In the code | gNB node | V |
| Old agent service `ocloud-telemetry-agent.service` | Running, code of commit `05da550`. perf and uncore are on, threads is skipped, health is `false`. | joule | L |
| REST API of the old agent, port 5010 | In use, no authentication. The ETHOS host reaches it. | joule | L |
| New agent: RAPL loop, `/window`, `/catalog`, chosen measurements, token check | Built and tested on the KVM. Not deployed. | - | V |
| Newest run folders | 2026-08-27 | joule | L |
| `once` mode | In the code | gNB node | V |
| DaemonSet in namespace `ocloud-telemetry` | Image built on the KVM, manifests rendered. Not pushed, not deployed. | - | V |
| Capture scripts | Monolithic conditions only | joule | V |
| Run viewer (`toolview/`), pandas loader (`analysis/`) | In the code | any host with run files | V |
| InfluxDB shipper `ocloud-shipper.service`, older version, source joule | Running | galileo | L |
| New shipper: closed runs only, exact times, joule and kepler | Built and tested on the KVM. Not installed. | - | V |
| Run retention (TD61) | Built and tested on the KVM. Not deployed. Compression starts as off on joule and kepler. | - | V |
| PM dictionary | Proposal, version 0.2.0. A test compares it with the catalog. | - | V |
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
| CPUs | 32, isolated odd CPUs 3 to 31 (R) | 32, isolated odd CPUs 3 to 31 (L) |
| Sockets | DU on socket 1, control on socket 0 (R) | 2. All isolated CPUs are on socket 1 (L). |
| RAPL domains | package and DRAM per socket (R) | package and DRAM per socket (L) |
| OCUDU DPDK cores | odd CPUs 3 to 31 (R) | odd CPUs 3 to 31 (R) |
| Fronthaul VF | `0000:ca:01.3` (V, code default) | `0000:ca:11.2`, NUMA node 1 (L) |

Addresses and paths are in [lab-parameters.md](../3-operations/lab-parameters.md).

## 6. Results so far

| Result | Source |
|---|---|
| Energy ladders for OCUDU and OAI monolithic, and for the OCUDU split (July 2026) | [findings.md](../4-reports/findings.md) |
| Platform facts, method rules and standards findings | [findings-ledger.md](../4-reports/findings-ledger.md) |
| August 2026 campaign: the split runs recorded the O1 sidecar, not the DU. The energy values are not affected. | [osc-contribution.md](osc-contribution.md), section 11.2 |
| In the same 30 s window, OCUDU runs had 6 samples and OAI runs had 29. | [osc-contribution.md](osc-contribution.md), section 10.6 |
| Energy method of July and August 2026: the mean of the sample `watts`, not summed joules. TB1 does not change these values. | `scripts/analyze.sh:25-26`, and `parse_telemetry.py:286-308` of the analysis folder `telemetry-analysis` |
| perf and uncore were on for OCUDU and off for OAI. The OCUDU means thus come from fewer samples. | `scripts/capture.sh:48-54` |

## 7. Unknown

| Unknown | Tracked in |
|---|---|
| RAPL, perf and the CPU placement of the pod on joule | tracker, section 3 |
| VF index, PTP domain and gNB configuration path of kepler | tracker, section 3 |
| Unit and file names of the shipper on galileo | tracker, section 3 |
| O2ims specification version for the adapter | TD10 in [design.md](design.md) |

## 8. Change log

| Date (UTC) | Change |
|---|---|
| 2026-12-14 | First version. R0: split work committed, docs restructured, decisions and tracker recorded. |
| 2026-12-14 | R0 follow-up: the lab guide improvements of 2026-11-19 moved into the operations documents. `NOTICE` added. |
| 2026-12-14 | R1a: telemetry contract version 1, condition vocabulary and measurement IDs written. Live state of joule, galileo, StarlingX and kepler recorded. |
| 2026-12-14 | R1b: TD54, TD56, TD57, TD59 and TD60 agreed. Module design written. Settings of the agent service on joule recorded. |
| 2026-12-14 | R1b branch 1: new agent, tests, image and DaemonSet built (TD58 agreed). The code on joule is commit `05da550` with one changed default. Next step: Ravi merges and deploys. |
| 2026-12-14 | R1b branch 2: run retention (TD61 agreed, compression off at the start), shipper fixed (TD12 changed and agreed), one condition vocabulary in the scripts, smaller agent fixes. joule: the run folder is on `/var`, 122 runs use 17 MB (Ravi). Next step: Ravi merges, updates the image and the shipper. |

## 9. References

- [architecture.md](architecture.md), [design.md](design.md), [plan.md](plan.md), [tracker.md](../tracker.md).
