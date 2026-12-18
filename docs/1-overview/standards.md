# Standards and related work

**Purpose:** the specifications and the related work that this repository depends on, and how far each source was read.
**Status:** current on 2026-12-14; the `pti-o2` performance rows on 2026-12-18.

**Read** means that the source was read for the planning chat. **Assumed** means that it was not read yet: the last column says what settles it.

## 1. Specifications

| Source | Version | Content that matters here | State | What settles it |
|---|---|---|---|---|
| O-RAN O2ims Interface Specification (O-RAN.WG6.TS.O2IMS-INTERFACE) | v7, v10, v12, v13 | A Performance API first appeared in v7 (measurement job query, PM subscription create). v10 brought a major update of `O2ims_InfrastructurePerformance`. Source: the O-RAN Alliance publication summaries. It is unknown whether the SMO can create a job with a start and a stop time, or can only query and subscribe. | Assumed | Read the specification text. TD10 in [design.md](design.md) selects the version. |
| O-RAN O2dms Kubernetes native API profile | unknown | It has no telemetry API in our use. | Assumed | Read the specification text. |
| O-RAN O2 General Aspects and Principles | unknown | Where the telemetry collection inside the O-Cloud sits. It is believed to be specific to the implementation. | Assumed | Read the specification text. |
| O-RAN.WG6.TR.O-CLOUD-ES | R004 v03.00 | Energy metrics for a node (`EC_node,*`, Table 6.2-2), power metrics (Table 6.2-1), CPU time as an estimation input (Table 6.3-2). | Carried over from the older documents of this repository, not read again | Read the clauses before R3 |
| O-RAN.WG6.TS.O-Cloud IM | R005 v07.00 | The measurement record model and the `extensions` field. | Carried over, not read again | Read the clauses before R3 |
| 3GPP TS 28.552 | unknown | Performance measurements. The PEE energy measurements belong to a physical network function with a sensor, so they do not fit a containerised DU. | Carried over, not read again | Read the PEE clauses |
| 3GPP TS 28.554 | unknown | Clause 6.7 defines the energy efficiency KPI. Clause 6.7.3.1.4 estimates the energy of a network function as the node energy times its share of the mean vCPU usage. | Carried over, not read again | Read clause 6.7 |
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

The path prefix is `/o2ims-infrastructurePerformance/v1`.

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
