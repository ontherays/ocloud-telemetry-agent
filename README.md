# ocloud-telemetry-agent

Energy and CPU telemetry for a 5G gNB on an O-RAN O-Cloud node.

## Purpose

The agent runs on the server that runs the gNB. It measures the energy of each CPU socket and the CPU use of each gNB function. It works with any RAN stack, because it reads only Linux kernel interfaces. It was used with OCUDU and OAI on StarlingX.

## Measurement method

- **Energy.** It reads the RAPL counters from sysfs (`/sys/class/powercap`), for each CPU package and its DRAM.
- **Attribution.** The DU runs alone on one socket, so the energy of that socket belongs to the DU. The agent uses no CPU-share model. Poll-mode threads look busy or idle to the kernel regardless of their work, so CPU time is not a valid energy estimate here.
- **CPU.** It reads `/proc` and cpuidle for cores, threads and gNB roles (DU, CU-UP, CU-CP).
- **Optional.** perf counters (IPC, frequency, memory bandwidth) and Redfish platform power.

## Status

| Part | State |
|---|---|
| Collectors, run files, REST API, DaemonSet manifest | works on joule |
| InfluxDB shipper | in use |
| Roles of a split gNB | in the code, not yet run on a deployed split gNB |
| Prometheus endpoint, StarlingX application, O2 performance service | planned |

Known bugs and open checks are in [docs/tracker.md](docs/tracker.md). The REST API has no authentication, so use it only in a lab network.

## Quick start

One run of 30 s, as root on the gNB node (Python 3.9 or later, no packages needed):

```bash
sudo python3 -m agent.once --label B-gnb-idle --window 30
```

As a DaemonSet:

```bash
kubectl apply -k deploy/
```

Full steps: [run a measurement](docs/3-operations/run-a-measurement.md) and [deploy the DaemonSet](docs/3-operations/deploy-daemonset.md).

Test the code:

```bash
python3 -m tests.test_correctness
```

## Output

Each run makes one folder with `manifest.json`, `summary.json`, `health.json` and CSV tables such as `power.csv`, `cores.csv` and `roles.csv`. All metrics are in the [metrics catalog](docs/2-interfaces/metrics-catalog.md).

## Repository

| Folder | Content |
|---|---|
| `agent/` | The agent: collectors, sampler, roles, file output, REST API |
| `scripts/`, `tools/` | Capture, analysis and Redfish scripts |
| `analysis/`, `toolview/` | pandas loader and raw run viewer |
| `deploy/` | Kustomize manifests |
| `influxDB/` | InfluxDB shipper |
| `pm-dictionary/`, `o2/` | Proposed PM dictionary and O2 data model |
| `tests/` | Correctness tests |
| `docs/` | Documentation: start with the [index](docs/README.md) |

## Licence

Apache License 2.0: see [LICENSE](LICENSE).
