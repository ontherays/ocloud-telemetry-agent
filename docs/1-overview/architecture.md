# Architecture

**Purpose:** the parts of the system, where each part runs and who manages it.
**Status:** sections 2 and 3 are current on 2026-12-19, the other sections on 2026-12-18. Each part is marked "in use" or "planned".

Addresses and node facts are in [lab-parameters.md](../3-operations/lab-parameters.md). Decisions (TD) are in [design.md](design.md).

## 1. Problem and approach

A DU with Split 7.2x uses poll-mode threads on isolated CPU cores. The CPU occupancy that the kernel reports does not follow the work of such threads. Energy estimates from CPU time are then wrong. This agent reads the energy counters of the CPU sockets (RAPL) directly. The DU has its own socket, so the energy of that socket belongs to the DU.

Collection is not standardised, but exposure is. The agent therefore reads the energy counters of the hardware directly, and the standards apply only to the output. No check of these counters against an external meter exists yet (TD89).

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
| Collector agent (`agent/`), with `/window` and `/metrics` | In use since 2026-12-14 on joule and since 2026-12-15 on kepler | joule and kepler, as a DaemonSet on platform cores | StarlingX application `ocloud-telemetry` since 2026-12-17: see [starlingx-app.md](../3-operations/starlingx-app.md) |
| Old agent | Disabled, kept as the rollback | joule: see [host-service.md](../3-operations/host-service.md) | systemd on joule |
| Run files | In use | joule, on a host path | Agent |
| Capture scripts (`scripts/`, `tools/`) | In use | joule | Operator |
| Viewer (`toolview/`) and loader (`analysis/`) | In use | joule or any host with the run files | Operator |
| Redfish probe (`tools/redfish_probe.py`) | In use | a host that reaches the BMC | Operator |
| InfluxDB shipper (`influxDB/`) | In use | galileo | systemd on galileo |
| PDU collector (`pdu_collector/`) | In use since 2026-12-16 | galileo: see [pdu-collector.md](../3-operations/pdu-collector.md) | systemd on galileo |
| Prometheus | In use since 2026-12-17, with 365 days and the NodePort since 2026-12-18 | worker-0 or worker-1: see [prometheus-app.md](../3-operations/prometheus-app.md) | StarlingX application `ocloud-prometheus` |
| O2ims performance API (`pti-o2` fork) | In use since 2026-12-18 | the `o2api` pod in namespace `oran-o2`, on worker-0 or worker-1 | StarlingX application `oran-o2` `24.09-25.perf2` (TD88) |
| FOCOM report receiver | In use since 2026-12-19 | FOCOM 0.3.0, SMO | `o2-focom-nfo` repository (TD91) |
| O2 data model (`o2/`) | Data model only, no service | nowhere | - |

The shipper runs on galileo because joule cannot reach the SMO. It stays the path to the analysis store (TD12). The agent limits the size of the run folder (TD61). Compression of old runs is off.

Prometheus holds 365 days of data. Its NodePort 30909 serves the readers outside the cluster, with the users `ethos` and `o2ims` (TD90). The O2ims API reads it inside the cluster, on the ClusterIP Service, port 9090. ETHOS reads the CPU and server energy from FOCOM first, then from Prometheus. It reads `/window` for the comparison and as the last resort (TD12).

### 2.1 Machines and data paths

Machines, services and data paths of the test bed. All lines exist today.

```mermaid
flowchart LR
  subgraph KVM["KVM"]
    CON["Testbed Console"]
    ETHOS["ETHOS rApp<br/>run records: pkg0_w, pkg1_w, EE KPI"]
    KCTL["kubectl<br/>agent token and Prometheus password files"]
  end

  subgraph GAL["galileo"]
    VMS["controller-0 and controller-1 VMs<br/>StarlingX control plane, OAM network<br/>applications ocloud-telemetry, ocloud-prometheus, oran-o2"]
    PC["PDU collector :5020<br/>server and RU outlets"]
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
    PROM[("Prometheus, 365 days<br/>NodePort 30909, users ethos and o2ims")]
    ADP["O2ims with the performance API<br/>oran-o2 24.09-25.perf2<br/>a report every 10 s for each subscription"]
  end

  subgraph SMO["SMO"]
    INFLUX[("InfluxDB<br/>bucket infra-telemetry")]
    FOCOM["FOCOM and NFO<br/>FOCOM stores the report samples, 30 days"]
  end

  REG["image registry"]

  CON -->|"test plan with telemetry"| ETHOS
  ETHOS -->|"GET /window, /catalog<br/>POST /experiment/start, stop"| AG
  AG -->|"read every 1 s"| HW
  AG --> BUF
  AG -->|"write run files"| RUNS
  KCTL -->|"Secrets, node label, checks"| VMS
  VMS -->|"deploy the pods"| AG
  VMS -->|"deploy"| PROM
  VMS -->|"deploy"| ADP
  REG -->|"images, at the application apply"| VMS
  SHIP -->|"rsync pull of closed runs"| RUNS
  SHIP --> MIR
  MIR -->|"line protocol, node tag"| INFLUX
  ETHOS -->|"GET /window, /catalog<br/>POST /experiment/start, stop"| AG2
  AG -->|"/metrics every 1 s"| PROM
  AG2 -->|"/metrics every 1 s"| PROM
  PC -->|"/metrics every 5 s"| PROM
  PC -->|"/window, RU energy"| ETHOS
  PROM -->|"CPU and server energy, second source"| ETHOS
  PROM -->|"energy samples"| ADP
  ADP -->|"energy reports every 10 s"| FOCOM
  FOCOM -->|"CPU and server energy of a run, first source"| ETHOS
```

### 2.2 One test run

One test run from the test plan to InfluxDB. Legend: every step is in use today: the Console and ETHOS calls, and the agent, run folder and shipper steps. Not in this diagram: ETHOS also reads the energy of the windows from FOCOM and from Prometheus (TD12). FOCOM is its first source since 2026-12-19.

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

## 3. O2 energy path (in use end to end)

A solid line is in use, a dashed line is planned. The label of each line names the call. For the call direction of each part, see section 10.

```mermaid
flowchart LR
  subgraph OCLOUD["O-Cloud (StarlingX)"]
    subgraph NODES["gNB nodes"]
      AJ["agent on joule"]
      AK["agent on kepler"]
    end
    PROM[("Prometheus, 365 days<br/>NodePort 30909, users ethos and o2ims")]
    ORANO2["oran-o2 24.09-25.perf2<br/>inventory, alarms, performance"]
    KAPI["kube-apiserver"]
    PODS["gNB pods with label o2dms.nfDeploymentId"]
    PROM -- "scrape /metrics" --> AJ
    PROM -- "scrape /metrics" --> AK
    PROM -- "scrape /metrics" --> PC
    ORANO2 -- "query, raw energy samples" --> PROM
    KAPI --> PODS
    AJ -. "resolve label on own node" .-> PODS
    AK -. "resolve label on own node" .-> PODS
  end
  PC["PDU collector (galileo)"]
  subgraph SMO["SMO"]
    FOCOM["FOCOM"]
    NFO["NFO"]
    ETHOS["ETHOS"]
  end
  FOCOM -- "O2ims inventory, alarms" --> ORANO2
  FOCOM -- "O2ims performance subscription" --> ORANO2
  ORANO2 -- "energy report every 10 s" --> FOCOM
  ETHOS -- "query, CPU and server energy, second source" --> PROM
  ETHOS -- "energy of a run window, first source" --> FOCOM
  ETHOS -- "deploy" --> NFO
  NFO -- "O2dms" --> KAPI
```

| Part | State | Runs on | Managed by | Decision |
|---|---|---|---|---|
| Agent with a `/metrics` endpoint | In use since 2026-12-17 | joule and kepler, on platform cores | StarlingX application `ocloud-telemetry`, from the active controller | TD4, TD5, TD7, TD81 |
| Prometheus | In use since 2026-12-17 | worker-0 or worker-1 | StarlingX application `ocloud-prometheus` | TD12, TD87, TD90 |
| O2ims performance extension of `pti-o2` | In use since 2026-12-18 | the `o2api` pod of `oran-o2`, on worker-0 or worker-1 | StarlingX application `oran-o2` `24.09-25.perf2` | TD10, TD88 |
| FOCOM report receiver and performance client | In use since 2026-12-19, FOCOM 0.3.0 | SMO | `o2-focom-nfo` repository | TD1, TD91 |
| ETHOS run energy from Prometheus | In use since 2026-12-18, the second source since 2026-12-19 | ETHOS host | ETHOS repository | TD12 |
| ETHOS run energy from FOCOM | In use since 2026-12-19, the first source | ETHOS host | ETHOS repository | TD12, TD49 |
| FOCOM (inventory, alarms), NFO | In use | SMO | `o2-focom-nfo` repository | - |

The performance API delivers a report every 10 s to each subscriber. FOCOM is the subscriber since 2026-12-19. It stores the samples for 30 days and serves the energy of a window ([o2ims-performance-design.md](o2ims-performance-design.md), section 11.4). ETHOS takes the energy of each run from it since the same day (section 11.5 there). The receiver is described in the FOCOM receiver design (`o2-focom-nfo`, `docs/1-overview/focom-performance-design.md`). The join of the energy with a deployment on the node is proposed only (TD9).

FOCOM is the SMO client of O2ims. The NFO is the SMO function that deploys network functions over O2dms. ETHOS is the test application that runs the energy campaigns.

## 4. Split between O2ims and O2dms

| Data | Interface | Reason |
|---|---|---|
| Energy and CPU of a node or socket | O2ims | It is a property of the infrastructure (TD2). |
| Identity of a deployment: ID, pods, node | O2dms | The label `o2dms.nfDeploymentId` is on the pods. O2dms has no telemetry API (TD2). |
| Data volume of the gNB | O1 | It is a property of the network function. |

The energy of a deployment is the join of the first two rows. TD9 proposes that the agent makes this join on its own node. The efficiency KPI also needs the third row.

## 5. Role matching (in use)

A role is a set of processes. With the lab settings, the agent reports `cu` and `du` for a split gNB and `gnb` for a mono gNB. The rules are in `agent/roles.py`, `DEPLOYED_ROLES`. `GNB_ROLES` replaces them. A `GNB_COMM` other than `gnb,nr-softmodem` gives one role `gnb`.

### 5.1 Modes that ETHOS deploys

| Mode | Role | Process name | Command line contains | Evidence |
|---|---|---|---|---|
| OCUDU mono | `gnb` | `gnb` | - | chart `ocudu-gnb`, `resources/entrypoint.sh:543` |
| OAI mono | `gnb` | `nr-softmodem` | `-O /tmp/gnb.yaml` | chart `oai-gnb-fhi-72`, `templates/deployment.yaml:206` |
| C1: OAI CU, OAI DU | `cu` | `nr-softmodem` | `-O /opt/oai-gnb/etc/gnb.yaml` | 25 pilot manifests of 2026-12-19 |
| | `du` | `nr-softmodem` | `-O /tmp/gnb.yaml` | the same manifests |
| C2: OCUDU CU, OCUDU DU | `cu`, `du` | `ocu`, `odu` | - | `resources/entrypoint.sh:238` and `:421` |
| C3: OAI CU, OCUDU DU | `cu` | `nr-softmodem` | `-O /opt/oai-gnb/etc/gnb.yaml` | chart `oai-cu-ocudu` |
| | `du` | `odu` | - | chart `ocudu-du-oai` |
| C4: OCUDU CU, OAI DU | `cu` | `ocu` | - | chart `ocudu-cu-oai` |
| | `du` | `nr-softmodem` | `-O /tmp/gnb.yaml` | chart `oai-du-ocudu`, `templates/deployment.yaml:213` |

An OAI DU and an OAI mono gNB have the same process name and the same configuration path. The agent calls the process `du` while a CU runs on the same node, and `gnb` otherwise. Each ETHOS profile puts both functions on one node.

Two limits follow. An OAI DU with its CU on another node is reported as `gnb`. If the CU stops first, the OAI DU is reported as `gnb` until it stops. The window then has the quality flag `role_changed`.

### 5.2 Older process names

These names were measured on joule on 2026-09-02. They need `GNB_ROLES`.

| Stack | Function | Process name | Command line contains |
|---|---|---|---|
| OCUDU split | CU-UP | `ocuup` | - |
| OCUDU split | CU-CP | `ocucp` | - |
| OAI split | DU | `nr-softmodem` | `-O /tmp/du.conf` |
| OAI split | CU-CP | `nr-softmodem` | `-O /tmp/cucp.conf` |
| OAI split | CU-UP | `nr-cuup` | `-O /tmp/cuup.conf` |

The matcher syntax is in [run-a-measurement.md](../3-operations/run-a-measurement.md), section 5.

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

The path is in use end to end since 2026-12-19. ETHOS uses the FOCOM REST API. The diagram leaves out the fallbacks: Prometheus, then `/window`.

```mermaid
flowchart LR
  subgraph KVM["oai-gnb-KVM 192.168.8.78"]
    CON["Testbed Console"]
    ETHOS["ETHOS rApp"]
  end
  FOCOM["FOCOM (SMO)"]
  subgraph WRK["worker-0 or worker-1 (TD87, TD91)"]
    O2["O2ims"]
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
  FOCOM -->|"O2ims performance API, subscription"| O2
  O2 -->|"energy report every 10 s"| FOCOM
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

ETHOS still marks the run start and stop on the agents (POST /experiment/start, stop).

### 10.4 Energy of one run over the O2ims path

```mermaid
sequenceDiagram
  participant E as ETHOS rApp
  participant F as FOCOM (SMO)
  participant O as O2ims (worker-0 or worker-1)
  participant P as Prometheus
  participant C as PDU collector (galileo)
  loop every 10 s
    O->>P: query over the report window
    P-->>O: raw CPU and server energy samples
    O->>F: energy report, stored for 30 days
  end
  par CPU and server energy
    E->>F: energy of the run window
    F-->>E: energy from the stored samples
  and RU energy
    E->>C: GET /window, RU outlets only
    C-->>E: RU outlet energy
  end
```

### 10.5 Prometheus as the hub

Agreed by Ravi, 2026-12-18 (TD12, TD90). A solid arrow is a call that exists or is agreed. A dashed arrow is a fallback or a later call. The O2ims performance API runs since 2026-12-18 (R3). FOCOM subscribes to it, and ETHOS reads from FOCOM, since 2026-12-19.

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
  ETHOS -->|"CPU and server energy, second source: NodePort 30909, basic auth"| PROM
  ETHOS -->|"CPU and server energy, first source"| FOCOM
  FOCOM -->|"O2ims performance subscription"| O2P
  O2P -->|"energy report every 10 s"| FOCOM
  O2P -->|"query: ClusterIP 9090"| PROM
  ETHOS -.->|"last resort: GET /window"| AG
  ETHOS -->|"RU energy: GET /window"| PC
  PROM -->|"GET /metrics every 1 s"| AG
  PROM -->|"GET /metrics every 5 s"| PC
  PROM -.->|"optional (TD89)"| PM
  TG -.->|"later: read"| PROM
  TG -.->|"later: write"| IDB
```

The source order of ETHOS for the CPU and server energy is the FOCOM report, then Prometheus, then `/window`. The Telegraf relay calls both Prometheus and InfluxDB, so its two arrows start at the relay.
