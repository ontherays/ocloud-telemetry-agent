# Architecture

**Purpose:** the parts of the system, where each part runs and who manages it.
**Status:** current on 2026-12-14. Each part is marked "in use" or "target (not built)".

Addresses and node facts are in [lab-parameters.md](../3-operations/lab-parameters.md). Decisions (TD) are in [design.md](design.md).

## 1. Problem and approach

A DU with Split 7.2x uses poll-mode threads on isolated CPU cores. The CPU occupancy that the kernel reports does not follow the work of such threads. Energy estimates from CPU time are then wrong. This agent reads the energy counters of the CPU sockets (RAPL) directly. The DU has its own socket, so the energy of that socket belongs to the DU.

Collection is not standardised, but exposure is. The agent therefore reads the most accurate source, and the standards apply only to the output.

## 2. Current architecture (in use)

```mermaid
flowchart LR
  subgraph JOULE["joule (StarlingX worker, agent as DaemonSet)"]
    GNB["gNB processes"]
    KERNEL["sysfs, /proc, perf"]
    AGENT["telemetry agent"]
    FILES[("run files (CSV, JSON)")]
    GNB --- KERNEL
    KERNEL --> AGENT
    AGENT --> FILES
  end
  subgraph GALILEO["galileo"]
    SHIP["InfluxDB shipper"]
  end
  subgraph SMO["SMO host"]
    IDB[("InfluxDB bucket infra-telemetry")]
  end
  BMC["BMC (Redfish)"] --> PROBE["redfish_probe.py on another host"]
  PROBE -. "joined by run_id" .-> FILES
  FILES -- "rsync pull" --> SHIP
  SHIP -- "line protocol" --> IDB
```

| Part | State | Runs on | Managed by |
|---|---|---|---|
| Collector agent (`agent/`) | In use since 2026-12-14 | joule, as a DaemonSet (TD58): see [deploy-daemonset.md](../3-operations/deploy-daemonset.md) | StarlingX Kubernetes, with `kubectl` from the KVM |
| Old agent | Disabled, kept as the rollback | joule: see [host-service.md](../3-operations/host-service.md) | systemd on joule |
| Run files | In use | joule, on a host path | Agent |
| Capture scripts (`scripts/`, `tools/`) | In use | joule | Operator |
| Viewer (`toolview/`) and loader (`analysis/`) | In use | joule or any host with the run files | Operator |
| Redfish probe (`tools/redfish_probe.py`) | In use | a host that reaches the BMC | Operator |
| InfluxDB shipper (`influxDB/`) | In use | galileo | systemd on galileo |
| O2 data model (`o2/`) | Data model only, no service | nowhere | - |

The shipper runs on galileo because joule cannot reach the SMO. It stays the path to the analysis store (TD12). The agent limits the size of the run folder (TD61). Compression of old runs is off.

## 3. Target architecture (not built)

```mermaid
flowchart LR
  subgraph OCLOUD["O-Cloud (StarlingX)"]
    subgraph NODES["gNB nodes"]
      AJ["agent on joule"]
      AK["agent on kepler"]
    end
    PROM[("Prometheus")]
    ADAPTER["o2ims-perf adapter"]
    ORANO2["oran-o2 (inventory, alarms)"]
    KAPI["kube-apiserver"]
    PODS["gNB pods with label o2dms.nfDeploymentId"]
    PROM -- "scrape /metrics" --> AJ
    PROM -- "scrape /metrics" --> AK
    ADAPTER -- "increase() over a window" --> PROM
    KAPI --> PODS
    AJ -. "resolve label on own node" .-> PODS
    AK -. "resolve label on own node" .-> PODS
  end
  subgraph SMO["SMO"]
    FOCOM["FOCOM"]
    NFO["NFO"]
    ETHOS["ETHOS"]
  end
  FOCOM -- "O2ims performance" --> ADAPTER
  FOCOM -- "O2ims inventory, alarms" --> ORANO2
  ETHOS -- "energy report" --> FOCOM
  ETHOS -- "deploy" --> NFO
  NFO -- "O2dms" --> KAPI
```

| Part | State | Runs on | Managed by | Decision |
|---|---|---|---|---|
| Agent with a `/metrics` endpoint | Target (not built) | joule and kepler, on platform cores | StarlingX application, from the active controller | TD4, TD5, TD7 |
| Prometheus | Target (not built) | open, proposed: the controllers | open | TD11 |
| `o2ims-perf` adapter | Target (not built) | O-Cloud, beside `oran-o2` | open | TD8 |
| FOCOM performance client | Target (not built) | SMO | `o2-focom-nfo` repository | TD1 |
| ETHOS run fields | Target (not built) | ETHOS host | ETHOS repository | TD1 |
| `oran-o2`, FOCOM, NFO, ETHOS | In use, without performance data | StarlingX, SMO and the ETHOS host | their own repositories | - |

FOCOM is the SMO client of O2ims. The NFO is the SMO function that deploys network functions over O2dms. ETHOS is the test application that runs the energy campaigns.

## 4. Split between O2ims and O2dms

| Data | Interface | Reason |
|---|---|---|
| Energy and CPU of a node or socket | O2ims | It is a property of the infrastructure (TD2). |
| Identity of a deployment: ID, pods, node | O2dms | The label `o2dms.nfDeploymentId` is on the pods. O2dms has no telemetry API (TD2). |
| Data volume of the gNB | O1 | It is a property of the network function. |

The energy of a deployment is the join of the first two rows. TD9 proposes that the agent makes this join on its own node. The efficiency KPI also needs the third row.

## 5. Role matching (in use)

A role is a set of processes. `GNB_ROLES` declares the roles. Without it, one role named `gnb` comes from `GNB_COMM`. The names below were measured on joule on 2026-09-02.

| Stack | Function | Process name | Command line contains |
|---|---|---|---|
| OCUDU monolithic | gNB | `gnb` | `gnb -c /tmp/gnb-config.yml` |
| OCUDU split | DU | `odu` | - |
| OCUDU split | CU-UP | `ocuup` | - |
| OCUDU split | CU-CP | `ocucp` | - |
| OAI monolithic | gNB (two processes) | `nr-softmodem` | `-O /tmp/gnb.yaml` |
| OAI split | DU | `nr-softmodem` | `-O /tmp/du.conf` |
| OAI split | CU-CP | `nr-softmodem` | `-O /tmp/cucp.conf` |
| OAI split | CU-UP | `nr-cuup` | `-O /tmp/cuup.conf` |

OCUDU needs only the process name. OAI also needs the command line, because its DU and CU-CP are the same program. The syntax is in [run-a-measurement.md](../3-operations/run-a-measurement.md), section 5.

The F1 bridge of the OCUDU split is kernel forwarding, not a process. Its cost appears as soft interrupt time in `cores.csv`.

## 6. Constraints on a gNB node

| Constraint | Consequence | Decision |
|---|---|---|
| The DU runs on isolated CPUs with hard deadlines. | Light mode does no MSR or perf read on these CPUs. Detailed mode is a lab control. | TD6, TD7 |
| The energy of the platform socket is the reference. | The agent runs on platform cores. Its cost is part of the measured baseline, on both sockets of joule: see the note below. | TD7 |
| `energy_uj` is readable only by root. | The agent runs as root. | - |
| `/proc` must show the host processes. | The host service sees them directly. A pod needs `hostPID`. | TD19 |
| RAPL is local to a host. | One agent runs on each gNB node. | TD4 |

The agent uses perf and uncore only in a run that asks for them.

**Note on TD7.** The platform label pins the pod on joule: its CPU affinity is 0, 1, 4, 8 and 12 (Ravi, 2026-12-14). None of them is an isolated DU CPU. CPU 1 is on socket 1, the DU socket. A part of the cost of the agent is thus in the energy of package-1, not only in package-0. The size of this part is unknown (TD47).

## 7. Limitations

- RAPL has no domain per core on joule, only per package and for DRAM. Energy for one function needs a quiet socket.
- The network card, the radio unit and the fans are not measured. Redfish gives only the power of the whole server, about once per second.
- The occupancy of poll-mode cores says nothing about their work. It is useful only for the other cores.
- perf and uncore need root or `CAP_PERFMON`. OAI holds the PMU, so OAI runs have no PMU data.
- The health check compares the firewall and the routes with its first reading. It does not know the correct rules.
- All results are from one node (joule). The stale-counter limit (0.93) was tuned there.

## 8. Related tools

| Tool | Scope | Owner and licence |
|---|---|---|
| `nino-sideloader-service` | Throughput, PTP, network and fault injection | NTUST, Apache-2.0 |

It complements this agent: it measures the traffic, and this agent measures the energy.

## 9. References

- Workflows: [workflows.md](workflows.md). Deployment: [deployment-plan.md](deployment-plan.md). Metrics: [metrics-catalog.md](../2-interfaces/metrics-catalog.md).
- Specifications: [standards.md](standards.md).
- Code: `agent/service.py`, `agent/roles.py`, `influxDB/influx_ship.py`, `deploy/`.
