# Deployment plan

**Purpose:** the target deployment of the agent, Prometheus and the adapter on StarlingX.
**Status:** plan, 2026-12-14. The DaemonSet runs on joule (TD58). The StarlingX application, Prometheus and the adapter are not built. Every command here is **planned, not yet run**, so its expected output is unknown.

The deployment in use today is the DaemonSet of TD58 on joule: see [deploy-daemonset.md](../3-operations/deploy-daemonset.md). Its image and manifests are the starting point for this plan.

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

The label is `ocloud-telemetry=enabled` (TD58). The DaemonSet uses it in `nodeSelector`. The chart must tolerate the planned radio taint. The DaemonSet tolerates every taint.

## 3. Namespace, pod security and capabilities

The settings of the pod and their reasons are in [deploy-daemonset.md](../3-operations/deploy-daemonset.md), section 1. The pod has only the capability `PERFMON`. A light-only deployment can remove it (assumed).

## 4. Placement on platform cores

The pod gets the StarlingX label `app.starlingx.io/component: platform` (TD7). The agent then runs on platform cores. The label also pins our pod on joule (verified by its CPU affinity, 2026-12-14): see [architecture.md](architecture.md), section 6.

In light mode the agent makes no perf or MSR read on the isolated CPUs.

## 5. Configuration per node

A ConfigMap holds one settings file for each node: `deploy/base/nodes.yaml`. Secrets (agent token, Redfish credentials) go into a Kubernetes Secret, never into the ConfigMap.

The unknown kepler values are open checks in [tracker.md](../tracker.md), section 3. All node facts are in [lab-parameters.md](../3-operations/lab-parameters.md), section 4.

## 6. Prometheus

| Topic | Plan | State |
|---|---|---|
| Scrape target | `/metrics` on each agent pod, over the cluster network | endpoint in use since 2026-12-17 (TD81) |
| Discovery | Kubernetes pod or endpoint discovery in the agent namespace | pod discovery, built (TD86) |
| Place | worker-0 or worker-1, by a node affinity in the app overrides. controller-0 has no pod network (TB49), the controllers stay free for the platform, and joule and kepler run the gNB | agreed (TD87, replaces the controllers of TD67) |
| Storage | persistent volume | 20 GiB of the class `general` (TD67, TD86) |
| Retention and scrape interval | 30 days or 16 GiB; every 5 s | agreed (TD86) |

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
| Prometheus on worker-0 or worker-1 | None. After the loss of its worker, the pod and its volume move to the other worker. | assumed |
| Adapter | Its address must follow the active controller, for example through the floating address. | assumed |
| Application management | Continues on the new active controller. | assumed |

A planned swact test in R2 settles these rows. It needs approval from Ravi.

## 10. References

- StarlingX documentation: system applications, host labels, platform CPU placement.
- Code: `deploy/`. Decisions: TD4 to TD8 and TD11 in [design.md](design.md).
