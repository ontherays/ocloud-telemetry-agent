# Prometheus as a StarlingX application

**Purpose:** install Prometheus on the StarlingX worker node worker-0 or worker-1 as the application `ocloud-prometheus`. It scrapes the agents and the PDU collector and keeps the data on a volume.
**Status:** applied since 2026-12-17 15:57:48 UTC on worker-0 or worker-1 (TD87), package from `82ca41e`, checked (section 6 results). The earlier attempts are in the section 2 and section 6 results. Ravi runs every step. Each block names its host. Every command has its expected output in a comment.

The application holds the Helm chart `charts/ocloud-prometheus` and the FluxCD manifests of `stx-app-prometheus/` (TD86). It is separate from the agent application `ocloud-telemetry` ([starlingx-app.md](starlingx-app.md)). It uses the same namespace and the same token Secret, and changes neither.

## 0. Variables

Run this block first, in every new shell, on the KVM and on the controller. The values come from [lab-parameters.md](lab-parameters.md).

**KVM and active controller**

```bash
GALILEO=192.168.8.35; JOULE=192.168.206.82; KEPLER=192.168.206.238; CONTROLLER=10.10.10.2; APP_TAR=ocloud-prometheus-24.09-1.tgz   # lab addresses and the file name. Expected: no output
```

The KVM has no route to the controller. It reaches it through galileo: `ssh -J root@"$GALILEO" sysadmin@"$CONTROLLER"`. On the controller, run `source /etc/platform/openrc` before a `system` command.

## 1. Content

| Item | Value |
|---|---|
| Application | `ocloud-prometheus`, version `24.09-1`, `helm_repo: stx-platform` (`stx-app-prometheus/metadata.yaml`) |
| Chart | `ocloud-prometheus` 0.1.0: Deployment (1 replica, strategy Recreate), ConfigMap `ocloud-prometheus-config`, PersistentVolumeClaim `ocloud-prometheus-data`, Service `ocloud-prometheus` (ClusterIP, port 9090), ServiceAccount, Role and RoleBinding for pod discovery |
| Image | `quay.io/prometheus/prometheus:v3.13.7`, the newest patch of the long-term support release 3.13 (supported until 2027-07-31). Digest `sha256:4a0b8fb7c444afe57543df55000d0c3b56d396a91fbca5d13beacb84d2876e8d` (`docker pull` on the KVM, 2026-12-17) |
| Scrape | Every 5 s, timeout 4 s. Job `ocloud-agent`: the agent pods, found by the label `app=ocloud-telemetry-agent` in the namespace, port 5010, label `node` from the agent. Job `pdu-collector`: `192.168.206.200:5020` (TD67). Route `/metrics`, bearer token from the file `/etc/prometheus/token/token` |
| Token | Key `token` of the Secret `ocloud-telemetry-token`, mounted read-only. Not in the chart and not in the tarball |
| Storage | 20 GiB on the storage class `general` (Ceph RBD), mounted at `/prometheus`. Retention 30 days, or 16 GiB, whichever comes first. The claim has `helm.sh/resource-policy: keep` and stays after a remove |
| Placement | worker-0 or worker-1: a required node affinity on `kubernetes.io/hostname` in the lab values (TD87). The chart defaults have no placement rule. Requests 200m CPU and 512 MiB, limits 1 CPU and 1536 MiB |
| Security | User `nobody` (65534), read-only root filesystem, no privilege escalation, all capabilities dropped, no host network |
| Pull secret | `default-registry-key` (lab values). The apply copies the image into `registry.local:9001`, as for the agent |
| Namespace | `ocloud-telemetry`. The application does not make it and does not own it |
| Chart repository | Flux object `stx-platform-ocloud-prometheus`, URL of the `stx-platform` repository. The name differs from the one of the agent application, so a remove of one application keeps the other's object |

Checks on the KVM, 2026-12-17: `helm lint` passes with the chart defaults and with the lab values. `promtool check config` accepts the rendered configuration. The image started as `nobody` with a read-only root filesystem, and wrote only to the data volume. `tests/test_prometheus_app.py` repeats the render and the tarball checks.

## 2. Checks before the install

**Active controller**

```bash
system application-list | grep -E 'ocloud-telemetry|ocloud-prometheus'   # Expected: ocloud-telemetry applied, no ocloud-prometheus line
system host-show $(hostname) | grep -A3 capabilities | grep -o "Controller-[A-Za-z]*"   # this controller is the active one. Expected: Controller-Active
for t in $JOULE:5010 $KEPLER:5010 192.168.206.200:5020; do curl -s -m 5 -o /dev/null -w "$t %{http_code}\n" http://$t/healthz; done   # the controller reaches the three targets. Expected: 200, three times
```

Check that the controller can pull the image tag from quay.io without a login. The token stays in the variable `T` and is not printed.

**Active controller**

```bash
T=$(curl -s -m 10 "https://quay.io/v2/auth?service=quay.io&scope=repository:prometheus/prometheus:pull" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("token") or d.get("access_token"))')   # anonymous pull token. Expected: no output
curl -s -m 10 -I -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json' https://quay.io/v2/prometheus/prometheus/manifests/v3.13.7 | grep -i -E '^HTTP|docker-content-digest'   # Expected: HTTP/2 200 and sha256:4a0b8fb7c444afe57543df55000d0c3b56d396a91fbca5d13beacb84d2876e8d
```

**KVM**

```bash
kubectl -n ocloud-telemetry get deploy,pvc,svc -l app=ocloud-prometheus   # Expected: No resources found
kubectl -n ocloud-telemetry get secret ocloud-telemetry-token default-registry-key -o name   # Expected: secret/ocloud-telemetry-token and secret/default-registry-key
```

**KVM**

```bash
kubectl get nodes worker-0 worker-1 -o custom-columns=NAME:.metadata.name,TAINTS:.spec.taints   # Expected: worker-0 <none> and worker-1 <none>
for w in worker-0 worker-1; do kubectl get pods -A -o wide --field-selector spec.nodeName=$w | grep -E 'kube-multus-ds|calico-node|rbd-nodeplugin' | awk -v w=$w '{print w, $2, $4}'; done   # the pod network and the Ceph RBD plugin run on both workers. Expected: 6 lines, each Running
```

Before a redo after a failed apply, check that the old pod is gone and that the volume is free. The volume must not stay attached to a node that the new pod cannot use.

**KVM**

```bash
kubectl -n ocloud-telemetry get pods -l app=ocloud-prometheus   # Expected: No resources found
PV=$(kubectl -n ocloud-telemetry get pvc ocloud-prometheus-data -o jsonpath='{.spec.volumeName}'); echo "$PV"   # the volume of the kept claim. Expected: pvc- and an ID
kubectl get volumeattachments | grep "$PV"   # Expected: no line, or a line with worker-0 or worker-1. A line with controller-0 means the volume is still held there
```

If a line differs, stop and report it.

Results, 2026-12-17 (Ravi):

| Check | Result |
|---|---|
| Label of controller-0 and controller-1 | `node-role.kubernetes.io/control-plane` present (verified) |
| Taints of controller-0 and controller-1 | Only `NoSchedule` `node-role.kubernetes.io/control-plane` (verified) |
| Chart placement | The node selector and the tolerations matched the label and the taint. Replaced by worker placement after the apply below (TD87) (verified) |
| From controller-1: PDU collector `http://192.168.206.200:5020/healthz` | 200 (verified) |
| From controller-1: joule agent `http://192.168.206.82:5010/healthz` | 200 (verified) |
| First upload, 14:16 UTC, package from `13a86b3` | Refused: `upload-failed`, "charts specify no docker images." (`sysinv.log` line 5656). The image tag was empty in the chart values merged with the static overrides. Fixed on branch `prometheus-app-image-tag`: the overrides set `image.tag: v3.13.7` (verified) |
| Second upload, package from `002738c` | `uploaded` at 14:55:20 UTC. The `stx-platform` index count was 1 (verified) |
| First apply, started 14:54:54 UTC | "retrieving docker images" passed at 14:56:14. Then "Overall completion: 0%" until the abort at about 15:04. Flux: HelmRepository and HelmChart `Ready=True`, HelmRelease "Running 'install' action" (verified) |
| Pod on controller-0 | `ContainerCreating`, `FailedCreatePodSandBox`: "failed to find plugin multus in path [/var/opt/cni/bin]". The claim was `Bound` and its volume attached to controller-0 (verified) |
| Pods without host network | controller-0: 9 `Pending`, 0 `Running`, so it has no pod network (TB49). controller-1: 11 `Running` (verified) |
| worker-0 and worker-1 | No taints. Both run `kube-multus-ds`, `calico-node`, `rbd-nodeplugin` and `cephfs-nodeplugin`. worker-0 runs `nfo/nfo-core`; worker-1 runs `oran-o2/o2api` and `oai-test` pods (verified) |
| Recovery | `application-abort` (apply-failed, "operation aborted by user"), `application-remove` (uploaded at 15:10:55), `application-delete`. No Prometheus Flux object, Deployment, Service or RBAC object stayed. The claim stayed `Bound` (keep annotation). The old pod was still `Terminating` on controller-0, with the volume attached there. Agents 2/2 (verified) |

## 3. Build and copy

**KVM**

```bash
# run from: ~/ocloud-telemetry-agent, on main after the merge
git status --short   # Expected: no output
tools/build_stx_app.sh ~ stx-app-prometheus   # Expected: /home/oai-gnb/ocloud-prometheus-24.09-1.tgz, 11 file lines, 4 folder lines, then "image scan: quay.io/prometheus/prometheus:v3.13.7: passed", then three lines that end in "passed"
scp -J root@"$GALILEO" ~/"$APP_TAR" sysadmin@"$CONTROLLER":   # Expected: ocloud-prometheus-24.09-1.tgz  100% ...
```

The four gates are the image scan, the `helm lint` with the chart defaults, the `helm_repo` match, and the check for a Secret or a token. A failed gate writes no tarball.

## 4. Upload

The upload does not touch a running pod. StarlingX reads the image tags from the chart values and the static overrides, not from the rendered template. Every image of the application thus needs an explicit tag there. Without it, the upload fails with "charts specify no docker images."

If an earlier upload failed, delete its record first. Then do section 3 again, and continue with the upload.

**Active controller**

```bash
system application-delete ocloud-prometheus   # only after a failed upload. Expected: Application ocloud-prometheus deleted.
```

**Active controller**

```bash
system application-upload ~/"$APP_TAR"   # Expected: a table with status uploading
for i in $(seq 1 24); do s=$(system application-list | awk -F'|' '/ ocloud-prometheus /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *uploaded*|*failed*) break;; esac; sleep 5; done   # Expected last line: ... uploaded | completed
curl -s -m 10 http://192.168.206.1:8080/helm_charts/stx-platform/index.yaml | grep -c 'name: ocloud-prometheus'   # the chart is in the repository that Flux reads. Expected: 1
```

The last line is a gate. If it gives 0, stop. Remove the upload record with section 8 and report.

## 5. Apply

**Active controller**

```bash
system application-apply ocloud-prometheus   # Expected: a table with status applying
sudo tail -n 200 -f /var/log/sysinv.log | grep -i ocloud-prometheus   # read-only. Expected: lines about the image download and the apply. Press Ctrl-C to stop.
for i in $(seq 1 60); do s=$(system application-list | awk -F'|' '/ ocloud-prometheus /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; sleep 5; done   # Expected last line: ... applied | completed
```

If the progress stays at "Applying app ocloud-prometheus" for more than 3 minutes, check the chart lookup of Flux:

**KVM**

```bash
kubectl -n ocloud-telemetry get helmchart ocloud-telemetry-ocloud-prometheus -o jsonpath='{range .status.conditions[*]}{.type}={.status} {.reason}: {.message}{"\n"}{end}'   # Expected: Ready=True. Stalled=True means Flux will not retry.
```

If it shows `Stalled=True`, abort the apply and go to section 8:

**Active controller**

```bash
system application-abort ocloud-prometheus   # Expected: status apply-failed, "operation aborted by user"
```

## 6. Checks

**KVM**

```bash
kubectl -n ocloud-telemetry get pods -o wide -l app=ocloud-prometheus   # Expected: one pod Running, 0 restarts, on worker-0 or worker-1
kubectl -n ocloud-telemetry get pvc ocloud-prometheus-data   # Expected: Bound, 20Gi, general
kubectl -n ocloud-telemetry get ds ocloud-telemetry-agent   # the agents are unchanged. Expected: 2 2 2 2 2
kubectl -n ocloud-telemetry port-forward svc/ocloud-prometheus 9090:9090 > /dev/null 2>&1 & PF=$!   # Expected: a job number and a process ID
sleep 3; curl -s -m 10 http://127.0.0.1:9090/api/v1/targets | python3 -c 'import json,sys; [print(t["labels"]["job"], t["labels"].get("node", t["labels"]["instance"]), t["health"]) for t in json.load(sys.stdin)["data"]["activeTargets"]]'   # Expected: ocloud-agent joule up, ocloud-agent kepler up, pdu-collector 192.168.206.200:5020 up
```

Then compare Prometheus with the agent `/window` over the same 60 s. The script ends the window 10 s ago, so the last scrapes of the window are in Prometheus. It prints the end time `T`; keep it for the restart check below.

**KVM**

```bash
cat > ~/prometheus-window-check.py <<'EOF'
import json, os, sys, time, urllib.parse, urllib.request
end = float(sys.argv[1]) if len(sys.argv) > 1 else time.time() - 10
query = 'sum by (node) (increase(ocloud_telemetry_rapl_energy_joules_total{domain="package"}[60s]))'
url = "http://127.0.0.1:9090/api/v1/query?" + urllib.parse.urlencode({"query": query, "time": "%.3f" % end})
prom = {r["metric"]["node"]: float(r["value"][1]) for r in json.load(urllib.request.urlopen(url, timeout=20))["data"]["result"]}
token = open(os.path.expanduser("~/.ocloud-agent-token")).read().strip()
print("T %.3f" % end)
for node, host in (("joule", os.environ["JOULE"]), ("kepler", os.environ["KEPLER"])):
    req = urllib.request.Request("http://%s:5010/window?from=%.3f&to=%.3f&measurements=energy.package" % (host, end - 60, end), headers={"Authorization": "Bearer " + token})
    w = json.load(urllib.request.urlopen(req, timeout=20))
    window_j = sum(r["energy_j"] for r in w["energy"])
    print("%s prometheus %.2f J, window %.2f J, ratio %.4f, coverage %s" % (node, prom[node], window_j, prom[node] / window_j, w["coverage"]))
EOF
JOULE=$JOULE KEPLER=$KEPLER python3 ~/prometheus-window-check.py   # Expected: T, then joule and kepler with ratio 0.99 to 1.01 and coverage 1.0
```

`increase()` extrapolates the first and the last scrape in the window to its edges. The ratio is thus near 1, not exact. The exact energy of a window comes from `/window`.

Then restart the pod and read the same window again. The data must come from the volume.

**KVM**

```bash
kill $PF   # Expected: no output
kubectl -n ocloud-telemetry rollout restart deploy/ocloud-prometheus   # Expected: deployment.apps/ocloud-prometheus restarted
kubectl -n ocloud-telemetry rollout status deploy/ocloud-prometheus --timeout=300s   # Expected: successfully rolled out
kubectl -n ocloud-telemetry port-forward svc/ocloud-prometheus 9090:9090 > /dev/null 2>&1 & PF=$!   # Expected: a job number and a process ID
sleep 3; JOULE=$JOULE KEPLER=$KEPLER python3 ~/prometheus-window-check.py "${T:?set T to the value printed above}"   # Expected: the same prometheus values as before the restart
kill $PF   # Expected: no output
```

Results, 2026-12-17 (Ravi):

| Check | Result |
|---|---|
| Third upload, package from `82ca41e` (sha256 `c75a68b3...`) | `uploaded` at 15:39:42 UTC. The `stx-platform` index count was 1 (verified) |
| Apply, started 15:39:32 UTC | Stalled. The new pod on worker-1 waited with "Multi-Attach error ... already exclusively attached to one node". The old pod `ocloud-prometheus-68c8cc4c5-4hm62` on controller-0 stayed `Terminating` (`FailedKillPod`, `KillPodSandbox` "failed to find plugin multus in path [/var/opt/cni/bin]"). controller-0 kept the volume in `status.volumesInUse` (verified) |
| Force delete of the old pod, about 15:43:55 UTC | The volume stayed attached to controller-0 for more than 7 minutes. controller-0 never reported it unused (verified) |
| Recovery, section 8.1 | Abort, remove (`uploaded` at 15:54:49), volume ID check: PV `pvc-907776f2-d056-4018-a168-8098e56557e8`, handle ending in `7647ee91-9fb0-4c00-9c1c-5fa7de100743`, equal to the entry of controller-0. Claim deleted; it held no data, because Prometheus never started. The old PV stays `Released`, held by controller-0, 20 GiB of Ceph (TB49) (verified) |
| Apply without a new upload | `applying` at 15:54:39 UTC, `applied | completed` at 15:57:48 UTC (verified) |
| Targets | Three targets `up`, no error: `ocloud-agent` joule `http://192.168.206.82:5010/metrics`, `ocloud-agent` kepler `http://192.168.206.238:5010/metrics`, `pdu-collector` `http://192.168.206.200:5020/metrics` (verified) |
| `increase()` over 60 s against `/window` | joule 7842.6 J against 7841.6 J; kepler 7660.8 J against 7660.1 J; ratio 1.0001 on both (verified) |
| Restart (`rollout restart`) | The new pod read 8 series from the 60 s before the restart, from the volume (verified) |

## 7. Controller switchover and worker failure

Prometheus does not run on a controller, so a controller switchover does not move it (assumed, [deployment-plan.md](../1-overview/deployment-plan.md), section 9). If its worker fails, Kubernetes starts the pod on the other worker. The Ceph RBD volume then attaches there, because Ceph is network storage. The strategy Recreate and the access mode ReadWriteOnce keep a second pod from opening the same volume. A planned test settles this. It needs approval from Ravi.

## 8. Rollback and redo

**Active controller**

```bash
system application-remove ocloud-prometheus   # skip this line for a failed upload record. Expected: removing, then uploaded in application-list
system application-delete ocloud-prometheus   # Expected: Application ocloud-prometheus deleted.
```

**KVM**

```bash
kubectl -n ocloud-telemetry get ds ocloud-telemetry-agent   # Expected: 2 2 2 2 2
kubectl -n ocloud-telemetry get pvc ocloud-prometheus-data   # the data stays. Expected: Bound, 20Gi, general
kubectl -n ocloud-telemetry get helmrepository -o name   # Expected: helmrepository.source.toolkit.fluxcd.io/stx-platform, the one of the agent application
kubectl -n ocloud-telemetry get secret ocloud-telemetry-token -o name   # Expected: secret/ocloud-telemetry-token
```

The remove deletes the Deployment, the Service, the ConfigMap, the RBAC objects and the HelmRepository of this application. The volume claim `ocloud-prometheus-data` and its data stay, because the claim has `helm.sh/resource-policy: keep`. The agent application, its HelmRepository, the Namespace and the token Secret also stay.

For a redo, do sections 3 to 6 again. The new apply takes the kept claim over again. Helm adopts an object whose annotations `meta.helm.sh/release-name` and `meta.helm.sh/release-namespace` and label `app.kubernetes.io/managed-by` match the release. Here these are `ocloud-prometheus`, `ocloud-telemetry` and `Helm`.

To delete the data, do the step below only when you are sure. The step cannot be undone.

**KVM**

```bash
kubectl get storageclass general -o jsonpath='{.reclaimPolicy}{"\n"}'   # Expected: Delete. The volume and its data go with the claim
kubectl -n ocloud-telemetry delete pvc ocloud-prometheus-data   # Expected: persistentvolumeclaim "ocloud-prometheus-data" deleted
```

### 8.1 A volume held by a node that cannot clean up

The volume is ReadWriteOnce, so one node at a time can attach it. A node without a working pod network cannot stop the sandbox of the old pod. The node then keeps the volume, and the new pod cannot start. This happened on controller-0 on 2026-12-17 (TB49).

Symptoms:

- The new pod stays `ContainerCreating` with the event "Multi-Attach error ... already exclusively attached to one node".
- The old pod stays `Terminating` with `FailedKillPod` and a sandbox error, for example "failed to find plugin multus".
- The volume is in `status.volumesInUse` of the old node.

**KVM**

```bash
kubectl -n ocloud-telemetry get pods -o wide -l app=ocloud-prometheus   # Expected: the old pod Terminating on the old node, the new pod ContainerCreating
kubectl -n ocloud-telemetry get events --field-selector reason=FailedAttachVolume -o custom-columns=MSG:.message | grep -c Multi-Attach   # Expected: 1 or more
```

A force delete of the old pod alone does not free the volume. The node must report the volume as unused first, and a node that cannot clean up never does. Recover in this order.

1. Stop the apply and remove the application.

**Active controller**

```bash
system application-abort ocloud-prometheus   # Expected: status apply-failed, "operation aborted by user"
system application-remove ocloud-prometheus   # Expected: removing, then uploaded in application-list
```

2. Check that the volume of the claim is the one the old node holds.

**KVM**

```bash
PV=$(kubectl -n ocloud-telemetry get pvc ocloud-prometheus-data -o jsonpath='{.spec.volumeName}'); echo "$PV"   # Expected: pvc- and an ID
HANDLE=$(kubectl get pv "$PV" -o jsonpath='{.spec.csi.volumeHandle}'); echo "$HANDLE"   # Expected: the Ceph volume handle
NODE=$(kubectl get volumeattachments -o jsonpath="{range .items[?(@.spec.source.persistentVolumeName=='$PV')]}{.spec.nodeName}{end}"); echo "$NODE"   # Expected: the old node, for example controller-0
kubectl get node "$NODE" -o jsonpath='{range .status.volumesInUse[*]}{@}{"\n"}{end}' | grep -cF "$HANDLE"   # Expected: 1. The old node holds this volume
```

3. Check that no Prometheus pod is left.

**KVM**

```bash
kubectl -n ocloud-telemetry get pods -l app=ocloud-prometheus   # Expected: No resources found
```

4. Delete the claim, only if it holds no data that you need. Ravi decides. The old volume stays `Released` and held by the old node; the StarlingX admin cleans it up.

**KVM**

```bash
kubectl -n ocloud-telemetry delete pvc ocloud-prometheus-data   # Expected: persistentvolumeclaim "ocloud-prometheus-data" deleted
```

5. Apply again. The upload record stays after the remove, so no new upload is needed. The apply makes a new claim and a new volume.

**Active controller**

```bash
system application-apply ocloud-prometheus   # Expected: a table with status applying
for i in $(seq 1 60); do s=$(system application-list | awk -F'|' '/ ocloud-prometheus /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; sleep 5; done   # Expected last line: ... applied | completed
```

Then do the checks of section 6.

## 9. References

- Code: `charts/ocloud-prometheus/`, `stx-app-prometheus/`, `tools/build_stx_app.sh`. Tests: `tests/test_prometheus_app.py`.
- [design.md](../1-overview/design.md) TD5, TD8, TD67, TD81, TD86. [deployment-plan.md](../1-overview/deployment-plan.md), sections 6 and 9. Metric names: [metrics-catalog.md](../2-interfaces/metrics-catalog.md), section 9, and [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md), section 3.
- Prometheus long-term support releases: https://prometheus.io/docs/introduction/release-cycle/
- Prometheus configuration, `kubernetes_sd_config` and `authorization`: https://prometheus.io/docs/prometheus/latest/configuration/configuration/
