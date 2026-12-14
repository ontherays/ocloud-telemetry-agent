# Workflows

**Purpose:** the message sequences of the measurement system.
**Status:** current on 2026-12-14. Section 1 is in use. Sections 2 to 4 are targets (not built). The first ETHOS flow uses the agent REST API: see [telemetry-contract.md](../2-interfaces/telemetry-contract.md), section 7.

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

In the agent that runs on joule, perf and uncore run inside the sample loop, after the energy window (TB1 in [tracker.md](../tracker.md)). In the new agent, they have their own thread: see [agent-module-design.md](agent-module-design.md), section 3.

## 2. Test run with a report over O2 (target, R5)

```mermaid
sequenceDiagram
    participant ET as ETHOS
    participant NFO as NFO
    participant K8S as kube-apiserver (StarlingX)
    participant AG as Agent
    participant PR as Prometheus
    participant AD as o2ims-perf adapter
    participant FO as FOCOM
    Note over AG,PR: the agent measures all the time
    loop scrape interval
        PR->>AG: GET /metrics
        AG-->>PR: cumulative joules per socket
    end
    ET->>NFO: deploy the gNB
    NFO->>K8S: O2dms deployment
    K8S-->>NFO: deployment ready
    NFO-->>ET: nfDeploymentId
    ET->>ET: record the baseline window (start, stop)
    ET->>ET: start the traffic
    ET->>ET: record the traffic window (start, stop)
    ET->>FO: request a report for the windows
    FO->>AD: O2ims performance request
    AD->>PR: increase() over each window
    PR-->>AD: joules per socket
    AD-->>FO: report with a report ID
    FO-->>ET: report with the report ID
    ET->>ET: store pkg0_w, pkg1_w, EE KPI and o2_telemetry_ref
```

The trigger is the choice of a window, not the start of a capture (TD6). `o2_telemetry_ref` holds the report ID. It is unknown whether the specification lets the SMO create a job with a start and a stop time: see [standards.md](standards.md), section 1.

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

This control stays outside O2 (TD6). PMU reads on isolated CPUs can raise the scheduling latency, so light mode never makes them (TD7). The new agent implements this control (built, not deployed).

## 5. References

- Code: `agent/service.py`, `agent/sampling/`, `influxDB/influx_ship.py`.
- API: [agent-rest-api.md](../2-interfaces/agent-rest-api.md). Shipper: [influx-shipper.md](../3-operations/influx-shipper.md).
