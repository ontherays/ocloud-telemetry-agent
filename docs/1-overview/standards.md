# Standards and related work

**Purpose:** the specifications and the related work that this repository depends on, and how far each source was read.
**Status:** current on 2026-12-14; the `pti-o2` performance rows and the O2ims, GA&P and 3GPP rows on 2026-12-18.

**Read** means that the source was read for the planning chat. **Assumed** means that it was not read yet: the last column says what settles it.

## 1. Specifications

| Source | Version | Content that matters here | State | What settles it |
|---|---|---|---|---|
| O-RAN O2ims Interface Specification (O-RAN.WG6.TS.O2IMS-INTERFACE) | R005 v13.00 | Clause 3.7, API 2.3.0: the SMO creates, reads, updates, suspends, resumes and deletes jobs, configures the retention, and manages subscriptions (table 3.7.3-1, all mandatory). Suspend takes an optional time window (3.7.6.2.9). The API defines no notification (3.7.5) and no report format (notes under 3.7.6.2.5). Dictionary paths in the inventory API (3.2.4.15, 3.2.4.16). | Read 2026-12-18 | TD10 selects v13. Design: [o2ims-performance-design.md](o2ims-performance-design.md). |
| O-RAN O2dms Kubernetes native API profile | unknown | It has no telemetry API in our use. | Assumed | Read the specification text. |
| O-RAN O2 General Aspects and Principles (O-RAN.WG6.TS.O2-GA&P) | R005 v12.00 | Clause 3.9: PM jobs collect into a store inside the O-Cloud, and a PSM in the IMS builds the reports (3.9.0, 3.9.9). The realization of the jobs is left to the implementation (3.9.9). Job states and statuses (3.9.5.2), preinstalled jobs (3.9.5.3), retention (3.9.11). Clause 3.11 names reasons for O-Cloud energy management but defines no energy metric or API. | Read 2026-12-18 | - |
| O-RAN.WG6.TR.O-CLOUD-ES | R004 v03.00 | Energy metrics for a node (`EC_node,*`, Table 6.2-2), power metrics (Table 6.2-1), CPU time as an estimation input (Table 6.3-2). | Carried over from the older documents of this repository, not read again | Read the clauses before R3 |
| O-RAN.WG6.TS.O-Cloud IM | R005 v07.00 | The measurement record model and the `extensions` field. | Carried over, not read again | Read the clauses before R3 |
| 3GPP TS 28.552 | V20.4.0 (2026-09) | Clause 5.1.1.19: `PEE.AvgPower`, `PEE.MinPower`, `PEE.MaxPower` (W), `PEE.Energy` (kWh), temperature, voltage, current, humidity. Method SI, measured object ManagedElement, valid for a 5G PNF (5.1.1.19.1). No CPU or component energy measurement. | Read 2026-12-18, copy in `~/research/3gpp/` | - |
| 3GPP TS 28.554 | V20.3.0 (2026-09) | Clause 6.7.3: energy consumption KPIs in J. Clause 6.7.3.1.4 estimates the energy of a virtual compute resource from the node energy and its share of the mean vCPU usage. Clauses 6.7.3.1.5 to 6.7.3.1.7 name TS 28.552 5.1.1.19.3 for the NFVI node energy. | Read 2026-12-18 | - |
| 3GPP TS 28.310 | V20.1.0 (2026-09) | Clause 6.3.1: PNF energy from TS 28.552 5.1.1.19. Clause 6.3.2.1: the NFVI node is the finest grain at which energy can be measured, with embedded or external sensors. | Read 2026-12-18 | - |
| DMTF Redfish | DSP2046, DSP2051 | The source for the power of physical resources. | Carried over, not read again | Read the Power and PowerSubsystem schemas |

The findings about these specifications are S1 to S8 in [findings-ledger.md](../4-reports/findings-ledger.md). The clause mapping is in [osc-contribution.md](osc-contribution.md), section 7.2.

## 2. Implementations

| Source | Content that matters here | State |
|---|---|---|
| OSC INF O2 (`pti-o2`) release notes | 2.0.4 (J release) has no PM. The notes list 2.1.0 (K release, 2025-01-15) with a query API for PM jobs (`docs/release-notes.rst:123-131`), but no git tag 2.1.0 exists. The PM part needs "the WRA configuration" with Elasticsearch (`docs/release-notes.rst:97-98`). | Read |
| `pti-o2` performance API, versions | First commit `1b8d34e` (2024-12-25). First tag with it: 2.2.0 (2025-06-26). The route file is the same from 2.2.0 to master `afc3042` (2.5.0). StarlingX 11 `oran-o2` uses image 2.2.1 from `08e7fc6`. 2.3.0 moves Postgres 9.6 to 18 and Redis to Valkey (`docs/release-notes.rst:44-98`). | V, research note of 2026-12-17, `git tag --contains 1b8d34e` |
| `pti-o2` performance API, routes | Base `/o2ims-infrastructurePerformance` (`o2common/config/config.py:154-155`). GET only: `api_version`, `v1/api_versions`, `v1/measurementJobs` (filter, paging), `v1/measurementJobs/{measurementJobId}` (`o2ims/views/performance_route.py:36,52,81`). API version 1.0.0. `docs/swagger.yaml` has no performance path. | V, at tags 2.2.0 to master |
| `pti-o2` performance API, content and backend | Job definitions only, no values, no reports (`o2ims/views/performance_dto.py:38-110`). The O-Cloud makes one preinstalled job for each Elasticsearch `event.dataset`, interval fixed at 60 s (`o2ims/adapter/clients/pm_client.py:184-216`). Backend: Elasticsearch with Metricbeat `system` documents, not Prometheus (`pm_client.py:135-181`). Our 2.0.4 has no performance route (`o2ims/views/api_ns.py` at 2.0.4). | V, at tags 2.2.0 to master |
| StarlingX | StarlingX 10.0 (our 24.09) ships `oran-o2` 2.0.4. A later StarlingX lists `oran-o2` v2.2.1. The application version on our system is 24.09-25. It serves Inventory and Monitoring (alarms) only. | Read |
| `pti-o2` source structure | An older note of this repository says that the API uses Flask and has the parts O2API, Database and Watcher. | Assumed: the source in the applied application settles it |
| StarlingX `power-metrics` application | Technology Preview. It uses cAdvisor and Telegraf. It works at node and core level only, with no energy per pod. The default interval is 10 s. perf and MSR reads raise the scheduling latency. | Read |
| `openshift-kni/oran-o2ims` PR #5313 | A proposal for `O2ims_InfrastructurePerformance` (O2IMS v13, clause 3.7) over Prometheus or Thanos, with virtual PM jobs and a catalog that maps the metrics. | Assumed: only a search summary was read. The merge status is unknown. Reading the PR settles it. |

## 3. Conformance to O2ims_InfrastructurePerformance

Nothing in this repository serves an O2 endpoint. `o2/measurement_job.py` holds only a data model. The table is the conformance statement (ICS, ISO/IEC 9646-7) of July 2026 against O-RAN.WG6.TS.O2IMS-INTERFACE-R005-v12.00, clause 3.7, API version 2.2.0. The status column comes from that statement. TD8 changes the implementation from a `pti-o2` extension to our own adapter. TD10 decides the version.

The statement below is the old one against v12. TD10 selects v13, API 2.3.0, with all mandatory routes and NOTIFICATION delivery ([o2ims-performance-design.md](o2ims-performance-design.md), section 4). R3 rewrites the table for v13.

The path prefix of this old statement is `/o2ims-infrastructurePerformance/v1`. The fork uses `/o2ims-infrastructurePerformance/v2` (design section 4.1). The deviations of the fork are in design section 12.2.

| Resource | Method | In the specification | Status |
|---|---|---|---|
| `/measurementJobs` | POST, GET | mandatory | planned |
| `/measurementJobs/{id}` | GET, DELETE | mandatory | planned |
| `/measurementJobs/{id}` | PATCH | mandatory | not implemented |
| `/measurementJobs/{id}/suspend` and `/resume` | POST | mandatory | not implemented |
| `/performanceServiceConfiguration` | GET, PUT, PATCH | mandatory | not implemented |
| `/performanceSubscriptions` | POST (file delivery only), GET | mandatory | planned |
| `/performanceSubscriptions/{id}` | GET, DELETE | mandatory | planned |

A partial implementation does not conform, because every resource is mandatory. The declared deviations are:

| ID | Deviation | Reason |
|---|---|---|
| D1 | Reports are delivered as files only, not as notifications or streams. | Clause 3.7.5 says that the API specifies no notifications, but the delivery type NOTIFICATION is mandatory. Its structure is undefined. |
| D2 | The report format is a local profile. | Clause 3.7.6.2.5 does not specify the formats. |
| D3 | The PM dictionary is written by us. | O-Cloud-ES clause 6.2.2.1 leaves the dictionary to the vendor of the resource type. None exists for this type. |
| D4 | `collectionInterval` is 1 s for research. | The default is 300 s. An export for O2 condenses the samples to average, minimum and maximum (O2 GA&P, clause 3.9.10). |
| D5 | `EC_node,core` and `EC_node,uncore` are not reported. | joule has no such RAPL domain. |
| D6 | `EC_node,platform` is read from another host. | joule has no route to its own BMC. |

The measurement group `PollModeWorkload` is carried in `MeasurementJobRequest.extensions`. The O-Cloud IM allows extensions only when `preInstalledJob` is false.

## 4. Operator requirements

Open RAN MoU, energy efficiency technical priorities (Read): the O-Cloud software collects the power of the hardware components (CPU, NIC, accelerator, fans, PSU). It reports the energy efficiency over O2.

Known limit of this agent: RAPL covers only the CPU package and the DRAM. PSU power comes only from Redfish. NIC power is not measured.

## 5. Related work

| Work | Method | Limit for our use | State |
|---|---|---|---|
| CNCF Kepler, power attribution guide | Active energy = node energy x node CPU-usage ratio. Workload power = CPU-time share x active power. | Its own limitations section names C-states, P-states, the workload type and burstiness. | Read |
| TENORAN | OpenShift. Kepler per pod, PDUs and iDRAC. Tekton records the test window, then the collector queries it. | CU and DU are in one pod. No accuracy check of Kepler. No O1, O2 or VES. | Read |
| KubeWatt study | Compares the Kepler node energy with iDRAC: within 1 %. | The attribution to containers is unreliable. | Read |
| Crespo et al., energy-aware CPU orchestration with a dApp | Controls CPU and energy at OS level on srsRAN with a Split 8 radio. | The CPU occupancy follows the load there. It does not for Split 7.2x with DPDK. | Carried over |
| `cpu_service.py` (internal) | The predecessor of this agent. It used `nsenter` for each sample and an assumed 1 s window. | This agent replaces it. | Carried over |

More related work (Scaphandre, powerstat, POET, Shankaranarayanan et al., Bellal et al., Hoffmann et al.) is in [osc-contribution.md](osc-contribution.md), section 5.

## 6. Gap statement

No work combines these two parts. The first is accurate per-role vRAN energy, from socket isolation and RAPL. The second is its exposure to the SMO over a standard O2 interface. No work ties that energy to an O2dms deployment. This repository targets that gap.

## 7. References

1. O-RAN WG6, *O2ims Interface Specification*.
2. O-RAN WG6, *O2dms Interface Specification, Kubernetes native API profile*.
3. O-RAN WG6, *O2 General Aspects and Principles*.
4. O-RAN WG6, *O-Cloud Information Model*.
5. O-RAN WG6, *Study on O-Cloud Energy Savings* (Technical Report).
6. 3GPP TS 28.552, *5G performance measurements*.
7. 3GPP TS 28.554, *5G end-to-end KPIs*.
8. DMTF, *Redfish Resource and Schema Guide* (DSP2046) and *Redfish Telemetry* (DSP2051).
9. Intel, *User Wait Instructions Power Saving for DPDK PMD Polling Workloads*.
10. Lacava et al., *dApps: Distributed Applications for Real-Time Inference and Control in O-RAN*.
11. D'Oro et al., *dApps: Enabling Real-Time AI-Based Open RAN Control*.
