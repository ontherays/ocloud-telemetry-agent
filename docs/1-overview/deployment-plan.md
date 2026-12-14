# Deployment plan

**Purpose:** the target deployment of the agent, Prometheus and the adapter on StarlingX.
**Status:** plan, 2026-12-14. Nothing here is built. Every command is **planned, not yet run**, so its expected output is unknown.

The deployment in use today is the systemd service on joule: see [host-service.md](../3-operations/host-service.md). The manifests in `deploy/` are not deployed. They are the starting point for this plan: see [deploy-daemonset.md](../3-operations/deploy-daemonset.md).

## 1. StarlingX system application

The agent becomes a StarlingX system application: a FluxCD Helm chart in an application package (TD4). An operator manages it from the active controller.

Run all commands on the active controller, from the folder that holds the package and the values file.

Upload the package:

```bash
# run from: <package folder>
system application-upload <package>.tgz
# planned, not yet run: output unknown
```

Set the values for a node:

```bash
# run from: <package folder>
system helm-override-update <app> <chart> <namespace> --values <file>
# planned, not yet run: output unknown
```

Apply:

```bash
system application-apply <app>
# planned, not yet run: output unknown
```

Check:

```bash
system application-show <app>
# planned, not yet run: output unknown
```

Update:

```bash
# run from: <package folder>
system application-update <new-package>.tgz
# planned, not yet run: output unknown
```

Remove:

```bash
system application-remove <app>
# planned, not yet run: output unknown
```

Delete the package:

```bash
system application-delete <app>
# planned, not yet run: output unknown
```

Assumed: the syntax matches our StarlingX version. The command help on the controller settles it.

## 2. Node selection

A host label enables the agent on a node. A node without the label gets no agent.

```bash
system host-label-assign <host> <label>=enabled
# planned, not yet run: output unknown
```

The proposed label is `ocloud-telemetry=enabled` (TD58). The DaemonSet uses this label in `nodeSelector`, in place of the fixed host name joule (`deploy/daemonset.yaml:19-20`). The chart must tolerate the planned radio taint. The current manifest tolerates every taint (`deploy/daemonset.yaml:21-22`).

## 3. Namespace, pod security and capabilities

The namespace needs the pod security level `privileged`, because StarlingX enforces Pod Security Admission (`deploy/namespace.yaml`).

| Setting | Reason | Light mode | Detailed mode |
|---|---|---|---|
| `hostPID: true` | `/proc` shows the host processes | needed | needed |
| `runAsUser: 0` | `energy_uj` is readable only by root | needed | needed |
| `SYS_PTRACE` | Read the threads of other processes | needed (assumed) | needed |
| `PERFMON` | Use perf events | not needed (assumed) | needed |
| `SYS_ADMIN` | Some perf event classes | not needed (assumed) | open |
| `/sys`, read-only | RAPL, cpuidle, topology | needed | needed |
| `/mnt/debugging-logs`, read-write | Run files | only for run files | needed |

R1b tests the light mode without `PERFMON` and `SYS_ADMIN`. That test settles the assumptions.

## 4. Placement on platform cores

The pod gets the StarlingX label `app.starlingx.io/component: platform` (TD7). The agent then runs on platform cores, and its cost lands on the platform socket. Assumed: the label pins our pod in the same way as a StarlingX application pod. The CPU affinity of the running pod settles it.

In light mode the agent makes no perf or MSR read on the isolated CPUs.

## 5. Configuration per node

A ConfigMap holds one entry per node. Secrets (Redfish credentials, REST credentials) go into a Kubernetes Secret, never into the ConfigMap.

| Key | joule (from the code) | kepler |
|---|---|---|
| `WATCH_PCI` | `0000:ca:01.3` | `0000:ca:11.2` |
| `FH_IFACE` | `enp202s0f0` | `enp202s0f1` |
| `FH_VF` | `3` | unknown |
| `PTP_SOCK` | `/var/run/ptp4l-ptp-fh` | same (assumed) |
| `PTP_DOMAIN` | `24` | unknown |
| Redfish BMC | not set: joule has no route to its BMC | unknown |
| Isolated CPUs | odd CPUs 3 to 31, read from sysfs at start | odd CPUs 3 to 31, read from sysfs at start |
| OCUDU DPDK cores | odd CPUs 3 to 31 | odd CPUs 3 to 31 |

Sources for joule: `agent/config.py:52`, `agent/collectors/health.py:52-58`. The unknown kepler values are open checks in [tracker.md](../tracker.md), section 3. All node facts are in [lab-parameters.md](../3-operations/lab-parameters.md), section 4.

## 6. Prometheus

| Topic | Plan | State |
|---|---|---|
| Scrape target | `/metrics` on each agent pod, over the cluster network | endpoint not built (R2) |
| Discovery | Kubernetes pod or endpoint discovery in the agent namespace | proposed |
| Place | StarlingX controllers | open (TD11) |
| Storage | persistent volume | open (TD11) |
| Retention and scrape interval | - | open |

A counter that restarts at zero is normal for Prometheus. `increase()` corrects it. The agent must start each counter at zero when it starts. It must not export the raw RAPL value, because that value wraps.

## 7. Adapter exposure and authentication

The adapter runs on the O-Cloud side, beside `oran-o2` (TD8). FOCOM is its only client.

| Option | Note |
|---|---|
| mTLS plus OAuth2 | FOCOM already uses this toward `oran-o2`. |
| Other | Not studied |

The port, the service type and the certificate authority are open. R3 decides them.

## 8. Upgrade and rollback

1. Build a new package with a new version number.
2. Run the update from the active controller.
3. Check the application status and the age of the last sample.
4. If a check fails, update back to the previous package.

The agent holds no state that an upgrade must migrate. The energy counters restart at zero. A window that contains the restart has a short gap, so do not upgrade during a test run. Assumed: StarlingX restores the previous version when an update fails. The StarlingX documentation settles it.

## 9. Controller switchover (swact)

| Part | Expected effect of a swact on a duplex pair | State |
|---|---|---|
| Agent on a worker node | None. The pod does not depend on the active controller. | assumed |
| Prometheus on a controller | None, if both controllers stay up. After the loss of a controller, the pod needs its volume on the other one. | assumed |
| Adapter | Its address must follow the active controller, for example through the floating address. | assumed |
| Application management | Continues on the new active controller. | assumed |

A planned swact test in R2 settles these rows. It needs approval from Ravi.

## 10. References

- StarlingX documentation: system applications, host labels, platform CPU placement.
- Code: `deploy/`. Decisions: TD4 to TD8 and TD11 in [design.md](design.md).
