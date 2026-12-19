# Architecture

**Purpose:** the parts of the system, where each part runs and who manages it.
**Status:** current on 2026-12-18. Each part is marked "in use" or "target (not built)".

Addresses and node facts are in [lab-parameters.md](../3-operations/lab-parameters.md). Decisions (TD) are in [design.md](design.md).

## 1. Problem and approach

A DU with Split 7.2x uses poll-mode threads on isolated CPU cores. The CPU occupancy that the kernel reports does not follow the work of such threads. Energy estimates from CPU time are then wrong. This agent reads the energy counters of the CPU sockets (RAPL) directly. The DU has its own socket, so the energy of that socket belongs to the DU.

Collection is not standardised, but exposure is. The agent therefore reads the most accurate source, and the standards apply only to the output.

## 2. Current architecture (in use)

Arrows in this section follow the data. For the call direction, see section 10.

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
| Collector agent (`agent/`) | In use since 2026-12-14 on joule and since 2026-12-15 on kepler | joule and kepler, as a DaemonSet (TD58): see [deploy-daemonset.md](../3-operations/deploy-daemonset.md) | StarlingX Kubernetes, with `kubectl` from the KVM |
| Old agent | Disabled, kept as the rollback | joule: see [host-service.md](../3-operations/host-service.md) | systemd on joule |
| Run files | In use | joule, on a host path | Agent |
| Capture scripts (`scripts/`, `tools/`) | In use | joule | Operator |
| Viewer (`toolview/`) and loader (`analysis/`) | In use | joule or any host with the run files | Operator |
| Redfish probe (`tools/redfish_probe.py`) | In use | a host that reaches the BMC | Operator |
| InfluxDB shipper (`influxDB/`) | In use | galileo | systemd on galileo |
| O2 data model (`o2/`) | Data model only, no service | nowhere | - |

The shipper runs on galileo because joule cannot reach the SMO. It stays the path to the analysis store (TD12). The agent limits the size of the run folder (TD61). Compression of old runs is off.

### 2.1 Machines and data paths

Machines, services and data paths of the test bed. Legend: solid lines exist today, dashed lines are planned.

```mermaid
flowchart LR
  subgraph KVM["KVM"]
    CON["Testbed Console"]
    ETHOS["ETHOS rApp<br/>run records: pkg0_w, pkg1_w, EE KPI"]
    KCTL["kubectl<br/>agent token file"]
  end

  subgraph GAL["galileo"]
    VMS["controller-0 and controller-1 VMs<br/>StarlingX control plane, OAM network"]
    SHIP["ocloud-shipper service<br/>rsync over SSH"]
    MIR[("runs-mirror<br/>copy of closed runs")]
  end

  subgraph OCLOUD["StarlingX O-Cloud, cluster network"]
    subgraph JOULE["joule worker"]
      AG["telemetry agent pod, DaemonSet<br/>host network port 5010, platform CPUs"]
      HW["RAPL in /sys, /proc, cpuidle<br/>ptp4l socket"]
      BUF[("ring buffer, 6 h<br/>in memory")]
      RUNS[("/mnt/debugging-logs/runs<br/>CSV and manifest per run")]
    end
    subgraph KEP["kepler worker"]
      AG2["telemetry agent pod, DaemonSet<br/>host network port 5010, platform CPUs"]
    end
    PROM["Prometheus, planned R2"]
    ADP["O2ims Performance adapter<br/>planned R3"]
  end

  subgraph SMO["SMO"]
    INFLUX[("InfluxDB<br/>bucket infra-telemetry")]
    FOCOM["FOCOM and NFO"]
  end

  REG["image registry"]

  CON -->|"test plan with telemetry"| ETHOS
  ETHOS -->|"GET /window, /catalog<br/>POST /experiment/start, stop"| AG
  AG -->|"read every 1 s"| HW
  AG --> BUF
  AG -->|"write run files"| RUNS
  KCTL -->|"apply DaemonSet, label node"| VMS
  VMS -->|"schedule pod"| AG
  REG -->|"image pull with regcred"| AG
  SHIP -->|"rsync pull of closed runs"| RUNS
  SHIP --> MIR
  MIR -->|"line protocol, node tag"| INFLUX
  ETHOS -->|"GET /window, /catalog<br/>POST /experiment/start, stop"| AG2
  AG -.-> PROM
  PROM -.-> ADP
  ADP -.->|"O2ims, R3 and R4"| FOCOM
  FOCOM -.->|"R5"| ETHOS
```

### 2.2 One test run

One test run from the test plan to InfluxDB. Legend: every step is in use today: the Console and ETHOS calls, and the agent, run folder and shipper steps.

```mermaid
sequenceDiagram
  participant C as Console (KVM)
  participant E as ETHOS (KVM)
  participant A as Agent pod (joule)
  participant D as Run folder (joule disk)
  participant G as Shipper (galileo)
  participant I as InfluxDB (SMO)
  C->>E: test plan with telemetry block
  E->>A: POST /experiment/start (label, meta, measurements)
  A-->>E: run_id
  loop every 1 s
    A->>A: read RAPL and CPU, keep 6 h in memory
    A->>D: append CSV rows
  end
  E->>A: GET /window for the baseline window
  E->>A: GET /window for the traffic window
  A-->>E: joules, mean watts, coverage per socket
  E->>E: run record: pkg0_w, pkg1_w, EE KPI
  E->>A: POST /experiment/stop
  A->>D: summary.json (run closed)
  G->>D: rsync pull over SSH
  G->>I: write points with run_id and node tag
```

The request fields of `POST /experiment/start` come from `agent/api/server.py:6` and [telemetry-contract.md](../2-interfaces/telemetry-contract.md).

## 3. Target architecture (not built)

Arrows in this section follow the data. For the call direction, see section 10.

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
| Prometheus | Target (not built) | worker-0 or worker-1 | StarlingX application `ocloud-prometheus` | TD11, TD87 |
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

**Note on TD7.** The platform label pins the pod on joule and on kepler. On both nodes, its CPU affinity is 0, 1, 4, 8 and 12 (Ravi, 2026-12-14 and 2026-12-15). None of them is an isolated DU CPU. CPU 1 is on socket 1, the DU socket. A part of the cost of the agent is thus in the energy of package-1, not only in package-0. The size of this part is unknown (TD47).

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

## 10. Data paths: who calls whom

In these diagrams an arrow points from the caller to the component it calls. Prometheus pulls, so its arrows point to the agents and the collector.

The code of each call in sections 10.1 and 10.2 is in these files. Console: `testbed-console/console/rapps/ethos/client.py`. ETHOS: `ravi-ethos-rApp/execution/agent_client.py`, `execution/pdu_collector.py`, `execution/results_publisher.py` and `execution/telemetry_reader.py`. Shipper: `influxDB/influx_ship.py`. Addresses are in [lab-parameters.md](../3-operations/lab-parameters.md).

### 10.1 Until 2026-12-17 (agent image 2f030d1, deployed with kubectl)

```mermaid
flowchart LR
  subgraph KVM["oai-gnb-KVM 192.168.8.78"]
    CON["Testbed Console"]
    ETHOS["ETHOS rApp"]
  end
  JOULE["joule 192.168.206.82<br/>agent :5010<br/>reads RAPL inside the node"]
  KEPLER["kepler 192.168.206.238<br/>agent :5010<br/>reads RAPL inside the node"]
  subgraph GAL["galileo 192.168.8.35"]
    PC["PDU collector :5020"]
    SHIP["InfluxDB shipper"]
  end
  PDU["Raritan PDU 192.168.10.72"]
  IDB[("InfluxDB, SMO host 192.168.8.69:30138")]
  CON -->|"HTTP API: /jobs, /runs, /runs/ID/ee-kpi, /energy/now"| ETHOS
  ETHOS -->|"GET /window, /catalog<br/>POST /experiment/start, stop (token)"| JOULE
  ETHOS -->|"GET /window, /catalog<br/>POST /experiment/start, stop (token)"| KEPLER
  ETHOS -->|"GET /window (token)"| PC
  PC -->|"HTTPS read, view-only account"| PDU
  SHIP -->|"rsync over SSH, pull of closed runs"| JOULE
  SHIP -->|"rsync over SSH, pull of closed runs"| KEPLER
  SHIP -->|"write, bucket infra-telemetry"| IDB
  ETHOS -->|"write run results, bucket ethos-results"| IDB
  ETHOS -->|"query infra-telemetry: older runs and the freshness check"| IDB
```

### 10.2 After the StarlingX application and Prometheus

The StarlingX application part is in place since 2026-12-17. Prometheus is in place since 2026-12-17 on a worker; the diagram is unchanged.

```mermaid
flowchart LR
  subgraph KVM["oai-gnb-KVM 192.168.8.78"]
    CON["Testbed Console"]
    ETHOS["ETHOS rApp"]
  end
  subgraph APP["StarlingX application ocloud-telemetry (FluxCD)"]
    JOULE["joule 192.168.206.82<br/>agent :5010<br/>reads RAPL inside the node"]
    KEPLER["kepler 192.168.206.238<br/>agent :5010<br/>reads RAPL inside the node"]
  end
  PROM["Prometheus<br/>worker-0 or worker-1"]
  subgraph GAL["galileo 192.168.8.35"]
    PC["PDU collector :5020"]
    SHIP["InfluxDB shipper"]
  end
  PDU["Raritan PDU 192.168.10.72"]
  IDB[("InfluxDB, SMO host 192.168.8.69:30138")]
  CON -->|"HTTP API: /jobs, /runs, /runs/ID/ee-kpi, /energy/now"| ETHOS
  ETHOS -->|"GET /window, /catalog<br/>POST /experiment/start, stop (token)"| JOULE
  ETHOS -->|"GET /window, /catalog<br/>POST /experiment/start, stop (token)"| KEPLER
  ETHOS -->|"GET /window (token)"| PC
  PROM -->|"GET /metrics"| JOULE
  PROM -->|"GET /metrics"| KEPLER
  PROM -->|"GET /metrics, 192.168.206.200:5020"| PC
  PC -->|"HTTPS read, view-only account"| PDU
  SHIP -->|"rsync over SSH, pull of closed runs"| JOULE
  SHIP -->|"rsync over SSH, pull of closed runs"| KEPLER
  SHIP -->|"write, bucket infra-telemetry:<br/>runs in parallel for 30 days, then removed"| IDB
  ETHOS -->|"write run results, bucket ethos-results"| IDB
  ETHOS -->|"query infra-telemetry: older runs and the freshness check"| IDB
```

The application box shows a deploy relation, not a call. The rsync mirror on galileo stays after the shipper write is removed (TD71).

### 10.3 After the O2ims path

```mermaid
flowchart LR
  subgraph KVM["oai-gnb-KVM 192.168.8.78"]
    CON["Testbed Console"]
    ETHOS["ETHOS rApp"]
  end
  FOCOM["FOCOM (SMO)"]
  subgraph CTRL["StarlingX controllers"]
    O2["O2ims"]
  end
  subgraph WRK["worker-0 or worker-1 (TD87)"]
    PROM["Prometheus"]
  end
  JOULE["joule 192.168.206.82<br/>agent :5010"]
  KEPLER["kepler 192.168.206.238<br/>agent :5010"]
  subgraph GAL["galileo 192.168.8.35"]
    PC["PDU collector :5020"]
    SHIP["InfluxDB shipper"]
  end
  PDU["Raritan PDU 192.168.10.72"]
  IDB[("InfluxDB, SMO host 192.168.8.69:30138")]
  ETHOS -->|"R1, or the FOCOM REST API until the SMO supports R1"| FOCOM
  FOCOM -->|"O2ims performance API"| O2
  O2 -->|"query"| PROM
  PROM -->|"GET /metrics"| JOULE
  PROM -->|"GET /metrics"| KEPLER
  PROM -->|"GET /metrics, 192.168.206.200:5020"| PC
  ETHOS -->|"GET /window, RU outlets only"| PC
  PC -->|"HTTPS read, view-only account"| PDU
  CON -->|"unchanged: HTTP API"| ETHOS
  ETHOS -->|"unchanged: write, bucket ethos-results"| IDB
  SHIP -->|"unchanged: rsync over SSH, pull of closed runs"| JOULE
  SHIP -->|"unchanged: rsync over SSH, pull of closed runs"| KEPLER
```

The RU is not O-Cloud infrastructure, so its power is not read through O2ims.

Whether ETHOS still marks the run start and stop on the agents (POST /experiment/start, stop) on this path is not decided yet.

### 10.4 Energy of one run over the O2ims path

```mermaid
sequenceDiagram
  participant E as ETHOS rApp
  participant F as FOCOM (SMO)
  participant O as O2ims (StarlingX controllers)
  participant P as Prometheus
  participant C as PDU collector (galileo)
  par server energy
    E->>F: server energy for the run window
    F->>O: O2ims performance query for the window
    O->>P: query over the window
    P-->>O: CPU energy per node and socket, server outlet energy
    O-->>F: performance report
    F-->>E: server energy
  and RU energy
    E->>C: GET /window, RU outlets only
    C-->>E: RU outlet energy
  end
```

### 10.5 Prometheus as the hub

Agreed by Ravi, 2026-12-18 (TD12, TD90). A solid arrow is a call that exists or is agreed. A dashed arrow is a fallback or a later call. The O2ims performance API runs since 2026-12-18 (R3). The FOCOM and ETHOS calls to it are not built (R4, R5).

```mermaid
flowchart LR
  ETHOS["ETHOS rApp (KVM)"]
  FOCOM["FOCOM (SMO)"]
  O2P["O2ims performance API<br/>pti-o2 fork (TD88)"]
  PROM["Prometheus<br/>worker-0 or worker-1, 1 year"]
  AG["agents on joule and kepler<br/>/metrics and /window :5010"]
  PC["PDU collector (galileo) :5020"]
  PM["StarlingX power-metrics :9273"]
  TG["Telegraf relay"]
  IDB[("InfluxDB")]
  ETHOS -->|"CPU and server energy first: NodePort 30909, basic auth"| PROM
  ETHOS -->|"after R5: performance report"| FOCOM
  FOCOM -->|"O2ims performance query"| O2P
  O2P -->|"query: ClusterIP 9090"| PROM
  ETHOS -.->|"last resort: GET /window"| AG
  ETHOS -->|"RU energy: GET /window"| PC
  PROM -->|"GET /metrics every 1 s"| AG
  PROM -->|"GET /metrics every 5 s"| PC
  PROM -.->|"optional (TD89)"| PM
  TG -.->|"later: read"| PROM
  TG -.->|"later: write"| IDB
```

After R5 the source order of ETHOS for the CPU and server energy is the FOCOM report, then Prometheus, then `/window`. The Telegraf relay calls both Prometheus and InfluxDB, so its two arrows start at the relay.
