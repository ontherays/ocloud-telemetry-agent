# Documentation index

**Purpose:** one line per document, and the rules for all documents.
**Status:** current on 2026-12-14.

## 1. Documents

| File | Content |
|---|---|
| [tracker.md](tracker.md) | Round status, bugs (TB), open checks |
| **1-overview** | |
| [PROJECT-STATE.md](1-overview/PROJECT-STATE.md) | What exists and works now, and what is unknown |
| [architecture.md](1-overview/architecture.md) | Current and target architecture |
| [agent-module-design.md](1-overview/agent-module-design.md) | Modules, threads, rules and tests of the agent |
| [design.md](1-overview/design.md) | All design decisions (TD) |
| [workflows.md](1-overview/workflows.md) | Sequence diagrams |
| [plan.md](1-overview/plan.md) | Rounds R0 to R6, split work, OSC contribution |
| [o2ims-performance-design.md](1-overview/o2ims-performance-design.md) | Design of the O2ims performance extension of `pti-o2` (R3) |
| [deployment-plan.md](1-overview/deployment-plan.md) | Target deployment on StarlingX |
| [standards.md](1-overview/standards.md) | Specifications, conformance, related work |
| [osc-contribution.md](1-overview/osc-contribution.md) | OSC planning document of 2026-09-04 |
| **2-interfaces** | |
| [metrics-catalog.md](2-interfaces/metrics-catalog.md) | Every metric that the agent writes |
| [agent-rest-api.md](2-interfaces/agent-rest-api.md) | REST routes of the agent, version 1 |
| [telemetry-contract.md](2-interfaces/telemetry-contract.md) | Contract version 1 between the console, ETHOS and the agent |
| [pdu-collector-api.md](2-interfaces/pdu-collector-api.md) | REST routes of the PDU collector and its read path to the PDU |
| **3-operations** | |
| [run-a-measurement.md](3-operations/run-a-measurement.md) | Capture a ladder or a single run |
| [host-service.md](3-operations/host-service.md) | The old agent service on joule, disabled and kept as the rollback |
| [deploy-daemonset.md](3-operations/deploy-daemonset.md) | Install, roll back and configure the DaemonSet |
| [influx-shipper.md](3-operations/influx-shipper.md) | Shipper on galileo |
| [starlingx-app.md](3-operations/starlingx-app.md) | Build, upload and apply of the StarlingX application `ocloud-telemetry`, and the rollback |
| [prometheus-app.md](3-operations/prometheus-app.md) | Build, upload and apply of the StarlingX application `ocloud-prometheus`, its checks and the rollback |
| [prometheus-app.md](3-operations/prometheus-app.md), section 10 | View the data in the Prometheus web page, through a port-forward or the NodePort, with example queries |
| [pdu-collector.md](3-operations/pdu-collector.md) | View-only PDU user, install and checks of the PDU collector on galileo |
| [lab-parameters.md](3-operations/lab-parameters.md) | All lab addresses, ports, names and paths |
| **4-reports** | |
| [findings.md](4-reports/findings.md) | Energy campaign results, F1 to F16 |
| [findings-ledger.md](4-reports/findings-ledger.md) | Platform facts, method rules, standards findings |
| [pdu-slope-bias.md](4-reports/pdu-slope-bias.md) | Cause and size of the low server slope in the C1 pilot, and the fix |

The comparison with the sideloader is in the repository root: [ocloud-telemetry-agent-vs-sideloader.md](../ocloud-telemetry-agent-vs-sideloader.md). It is pinned to an older commit and is not a source for these documents.

## 2. Rules

1. Write ASD-STE100 plain English. Use short sentences and no em dashes.
2. Put the purpose and the status at the top of each document.
3. Write a fact in one place only. Link to it from other documents.
4. Put lab addresses in `lab-parameters.md`. A guide with host steps starts with one variables block that copies them, and its commands use the variables.
5. Never write a secret. A command reads a secret from a file or a prompt, never from the guide.
6. If a document and the code disagree, the code is right. Correct the document and add a tracker row.
7. Write "unknown" for an unknown value, and add an open check to the tracker.
8. Write a new decision in `design.md` with the next TD number.
9. Do not change numbers, labels or claims in `4-reports`.
10. A guide has no `<...>` placeholder in a command block. Each command block names its host in bold above it.
