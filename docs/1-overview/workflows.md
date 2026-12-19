# Workflows

**Purpose:** the message sequences of the measurement system.
**Status:** current on 2026-12-19. Sections 1 and 2 are in use. Sections 3 and 4 are targets (not built). The agent calls of ETHOS for each run are in [telemetry-contract.md](../2-interfaces/telemetry-contract.md), section 7.

Component descriptions are in [architecture.md](architecture.md). TD numbers are in [design.md](design.md).

## 1. Current measurement (in use)

```mermaid
sequenceDiagram
    participant OP as Operator or ETHOS
    participant AG as Agent on joule
    participant FS as Run files on joule
    participant SH as Shipper on galileo
    participant IDB as InfluxDB
    OP->>AG: start (REST start, or once mode)
    AG->>FS: manifest, health snapshot, gNB configuration
    loop each sample
        AG->>FS: append rows to the CSV tables
    end
    OP->>AG: stop (REST stop, or end of the window)
    AG->>FS: summary.json with the completeness verdict
    AG-->>OP: summary with run_id
    loop every 60 s
        SH->>FS: rsync pull of new run folders
        opt the run has its summary.json
            SH->>IDB: write line protocol
            SH->>SH: mark the run as shipped
        end
    end
```

perf and uncore have their own thread, apart from the energy samples: see [agent-module-design.md](agent-module-design.md), section 3.

## 2. Test run with the energy over O2 (in use)

```mermaid
sequenceDiagram
    participant ET as ETHOS
    participant AG as Agents and PDU collector
    participant PR as Prometheus
    participant O2 as O2ims performance API
    participant FO as FOCOM
    Note over AG,FO: this part runs all the time
    loop every 1 s (agents) and 5 s (PDU collector)
        PR->>AG: GET /metrics
        AG-->>PR: cumulative joules
    end
    loop every 10 s
        O2->>PR: query of the raw samples
        PR-->>O2: samples with timestamps
        O2->>FO: energy report
        FO->>FO: store the samples for 30 days
    end
    Note over ET: one test run
    ET->>ET: deploy the gNB, attach the UE
    ET->>ET: record the baseline window (start, stop)
    ET->>ET: run the traffic, record the traffic window
    loop each window
        ET->>FO: energy of the window
        FO-->>ET: energy, and the first and last report
        ET->>AG: GET /window for the RU energy
        AG-->>ET: RU energy
    end
    ET->>ET: store the power, the EE KPI, the source and o2_telemetry_reports
```

The trigger is the choice of a window, not the start of a capture (TD6). FOCOM answers from its store and does not ask the O-Cloud for a window. If FOCOM cannot give a level, ETHOS uses Prometheus, then `/window` (TD12). In compare mode, the default, ETHOS also reads these two sources and stores the ratios. `o2_telemetry_ref` holds the agent run ID. One production run used this flow: [o2ims-performance-design.md](o2ims-performance-design.md), section 11.5.

## 3. Join of energy and deployment (target, TD9 proposed)

```mermaid
sequenceDiagram
    participant NFO as NFO
    participant K8S as kube-apiserver (StarlingX)
    participant AG as Agent on the gNB node
    participant PR as Prometheus
    participant AD as o2ims-perf adapter
    NFO->>K8S: create pods with label o2dms.nfDeploymentId
    AG->>K8S: list the pods on the own node
    K8S-->>AG: pods with labels and container IDs
    AG->>AG: match container ID, process and role
    AG->>AG: read the socket of each role
    PR->>AG: GET /metrics
    AG-->>PR: role and socket series with nfDeploymentId
    AD->>PR: energy of the socket, filtered by nfDeploymentId
    PR-->>AD: joules for the deployment
```

The agent already records the container of a process (`agent/collectors/threads.py`). The pod has no access to the Kubernetes API. This target needs read access to pods.

## 4. Detailed capture as a lab control (target)

```mermaid
sequenceDiagram
    participant OP as Lab operator
    participant AG as Agent REST API
    participant PMU as perf and uncore
    participant FS as Run files
    Note over AG: light mode: RAPL and /proc only
    OP->>AG: start a detailed capture (authenticated)
    AG->>PMU: start the PMU collectors
    loop own cadence and own measured window
        PMU-->>AG: counters
        AG->>FS: append rows
    end
    OP->>AG: stop the detailed capture
    AG->>PMU: stop the PMU collectors
    Note over AG: back to light mode
```

This control stays outside O2 (TD6). PMU reads on isolated CPUs can raise the scheduling latency, so light mode never makes them (TD7). The agent on joule implements this control.

## 5. References

- Code: `agent/service.py`, `agent/sampling/`, `influxDB/influx_ship.py`.
- API: [agent-rest-api.md](../2-interfaces/agent-rest-api.md). Shipper: [influx-shipper.md](../3-operations/influx-shipper.md).
