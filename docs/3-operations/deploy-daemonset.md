# DaemonSet manifests (not in use)

**Purpose:** install, use and remove the agent on joule with Kustomize.
**Status:** not in use. The manifests in `deploy/` exist, but the DaemonSet is not deployed (Ravi, 2026-12-14). The agent in use is the host service in [host-service.md](host-service.md). The manifests stay as the starting point for R2. The commands come from the older README and were not run in this docs round. Each block holds one command. A `# run from:` line gives the working folder. The lines after the command show the expected output. It comes from the code or from the normal output of the tool, not from a captured run.

The target deployment is in [deployment-plan.md](../1-overview/deployment-plan.md).

## 1. Content of the manifest

| Object | Content |
|---|---|
| Namespace | `ocloud-telemetry`, pod security level `privileged` |
| DaemonSet | One pod, fixed to joule by host name. It tolerates every taint. |
| Service | ClusterIP, port 5010 |
| RBAC | Read access to pods and nodes. The code does not use it yet. |

| Setting | Value | Reason |
|---|---|---|
| `hostPID` | true | `/proc` shows the host processes |
| `runAsUser` | 0 | `energy_uj` is readable only by root (CVE-2020-8694) |
| `SYS_PTRACE` | added | Read the threads of other processes |
| `PERFMON` | added | Use perf when `perf_event_paranoid` is 2 |
| `SYS_ADMIN` | added | Some perf event classes |
| `/sys` | read-only | RAPL, cpuidle, topology |
| `/mnt/debugging-logs` | read-write | Run files |
| CPU and memory | request 100m and 128 Mi, limit 500m and 512 Mi | - |
| Liveness | TCP connect inside the pod | A second network interface can break an HTTP probe |

Redfish is off in the manifest, because joule has no route to its BMC.

## 2. Before you start

- Make sure that you have `kubectl` access to the cluster, with the right to create a namespace and a ClusterRole.
- Do not install the DaemonSet while the host service runs. Both start an agent on joule.
- Make sure that the image is in the registry. The name is in [lab-parameters.md](lab-parameters.md).
- The API has no authentication (TB11). Use it only in the lab network.
- Start the gNB before the agent. If no gNB runs at that time, the agent records no threads and no roles (TB2).

## 3. Install

1. Apply the manifests.

   ```bash
   # run from: ~/ocloud-telemetry-agent
   kubectl apply -k deploy/
   # namespace/ocloud-telemetry created
   # ...
   # daemonset.apps/ocloud-telemetry-agent created
   ```

2. Check that the pod runs.

   ```bash
   kubectl -n ocloud-telemetry get pods -o wide
   # NAME                           READY   STATUS    ...   NODE
   # ocloud-telemetry-agent-<id>    1/1     Running   ...   joule
   ```

3. Read the log. It lists the active and the skipped collectors.

   ```bash
   kubectl -n ocloud-telemetry logs daemonset/ocloud-telemetry-agent
   # [<time>] collector <name> SKIPPED: <reason>
   # [<time>] collectors active: <names>
   # serving on 0.0.0.0:5010
   ```

## 4. Start and stop a run

Use the REST API: see [agent-rest-api.md](../2-interfaces/agent-rest-api.md), section 5. The Service is reachable only inside the cluster.

## 5. Change a setting

1. Change the environment value in `deploy/daemonset.yaml`.
2. Apply the manifests again.

| Variable | Default | Meaning |
|---|---|---|
| `SAMPLE_INTERVAL` | 1.0 | Seconds between two readings |
| `RUNS_DIR` | `/mnt/debugging-logs/runs` | Output folder |
| `NODE_NAME` | empty | Node name in the manifest |
| `GNB_COMM` | `gnb,nr-softmodem` | Process names of a monolithic gNB |
| `GNB_ROLES` | empty | Roles of a split gNB: see [run-a-measurement.md](run-a-measurement.md), section 5 |
| `ROLE_REFRESH_S` | 5 | Seconds between two searches for role processes |
| `MIN_SAMPLES` | 3 | Minimum samples of a complete run |
| `GNB_CONFIG_PATH` | `/mnt/gnb-runtime/gnb-config.yml` | Configuration file to archive (TB7) |
| `ENABLE_PERF`, `ENABLE_UNCORE` | true | PMU collectors |
| `PERF_WINDOW`, `UNCORE_WINDOW` | 1 | Seconds per PMU window |
| `UNCORE_PROBE` | false | UPI and AVX-512 counters |
| `ENABLE_THREADS`, `ENABLE_CPUFREQ`, `ENABLE_NUMA`, `ENABLE_HEALTH` | true | Other collectors |
| `THREAD_MIN_PCT` | 0 | Hide threads below this CPU share |
| `WATCH_PCI` | `0000:ca:01.3` | PCI device for the NUMA check |
| `HEALTH_INTERVAL` | 120 | Seconds between two health checks |
| `PTP_DOMAIN`, `PTP_SOCK`, `PTP_GM_IDENTITY`, `FH_IFACE`, `FH_VF` | joule values | Health targets |
| `REDFISH_URL`, `REDFISH_USER`, `REDFISH_PASSWORD`, `REDFISH_CHASSIS` | empty, chassis 1 | Redfish on a node that reaches its BMC |
| `API_HOST`, `API_PORT` | 0.0.0.0, 5010 | REST API |

## 6. Remove

```bash
# run from: ~/ocloud-telemetry-agent
kubectl delete -k deploy/
# namespace "ocloud-telemetry" deleted
# ...
```

This command also deletes the namespace. The run files stay on joule.

## 7. Known limits of the container

The image has perf and procps, but no `pmc` and no `iptables-save`. The pod has no host network and no `/var/run`. The health result from the pod is therefore incomplete (TB19). The perf version must match the kernel of the node (`Dockerfile:3-5`).

## 8. References

- `deploy/`, `Dockerfile`, `agent/config.py:20-60`.
