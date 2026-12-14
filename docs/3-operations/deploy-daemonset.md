# Agent as a DaemonSet

**Purpose:** install, check, roll back and configure the agent on joule and kepler (TD58).
**Status:** prepared on 2026-12-14, **not deployed yet**. The image was built and tested on the KVM. The manifests were rendered, but no cluster received them. Ravi runs all steps. The lines after a command show the expected output, not a captured one.

Addresses and names are in [lab-parameters.md](lab-parameters.md). The agent that is in use until step 4 is in [host-service.md](host-service.md).

## 1. Content

| File | Content |
|---|---|
| `deploy/base/namespace.yaml` | Namespace `ocloud-telemetry`, pod security level `privileged` |
| `deploy/base/nodes.yaml` | ConfigMap with one settings file for each node |
| `deploy/base/daemonset.yaml` | The DaemonSet, port 5010 |
| `deploy/trial/` | The same DaemonSet on port 5011, to run beside the old agent. Run retention is off. |
| `Dockerfile` | `python:3.9-slim` with perf, `pmc`, `ip` and `pgrep` |

| Setting of the pod | Reason |
|---|---|
| `nodeSelector` `ocloud-telemetry=enabled` | Only labelled nodes get an agent |
| `hostNetwork` | ETHOS uses the address of the node, as today |
| `hostPID` | `/proc` shows the gNB processes |
| User 0 | Only root can read `energy_uj` |
| Capabilities: only `PERFMON` | perf with `perf_event_paranoid` 2. `/proc` needs no capability (tested on the KVM, 2026-12-14). |
| Host `/sys` at `/host/sys`, read-only | A container runtime can hide the powercap folder of the pod's own `/sys` (assumed) |
| `/mnt/debugging-logs` read-only, `runs` in it read-write | gNB configuration and run files |
| `/var/run/ptp4l-ptp-fh`, only this socket | Health check of PTP |
| `/run/ocloud-telemetry`, same path in the pod and on the host, read-write | Client socket of `pmc`: `ptp4l` sends its answer there (TB45). Kubernetes makes the folder if it is missing. |
| No service account token | The agent does not use the Kubernetes API |
| Label `app.starlingx.io/component: platform` | Run on platform CPUs (TD7, effect assumed) |

## 2. Install on joule

### Step 1: image and manifests (KVM)

```bash
# run from: ~/ocloud-telemetry-agent, on main after the merge
git status --short
# (no output: the image then holds only committed code)
```

```bash
TAG=$(git rev-parse --short HEAD); IMAGE=bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent; echo $TAG
# <commit>
```

```bash
docker build --build-arg VERSION=$TAG -t $IMAGE:$TAG .
# ... naming to bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:<commit>
```

```bash
docker login bmw.ece.ntust.edu.tw
# Login Succeeded
```

```bash
docker push $IMAGE:$TAG
# <commit>: digest: sha256:...
```

Write the trial manifest and the final manifest with this tag:

```bash
for v in trial base; do docker run --rm -v "$PWD/deploy":/d:ro registry.k8s.io/kustomize/kustomize:v5.4.3 build /d/$v | sed "s/IMAGE_TAG/$TAG/" > ~/agent-$v.yaml; done; grep image: ~/agent-*.yaml
# two lines, both with the tag <commit>
```

Make the token. This command does not print it:

```bash
(umask 077; openssl rand -hex 32 > ~/.ocloud-agent-token); wc -c ~/.ocloud-agent-token
# 65 /home/<user>/.ocloud-agent-token
```

```bash
scp ~/agent-trial.yaml ~/agent-base.yaml ~/.ocloud-agent-token <user>@<controller>:
# three files copied
```

### Step 2: checks on the node (joule)

The pod has no right to pass file permissions, so root must own these paths or they must be open to all.

```bash
stat -c '%U %a %n' /mnt/debugging-logs /mnt/debugging-logs/runs /mnt/debugging-logs/gnb-config.yml
# root 755 /mnt/debugging-logs/runs (runs: owner root, or mode 777)
```

If another user owns `runs` and others cannot write there, stop. The pod then needs the capability `DAC_OVERRIDE`.

```bash
ls -l /var/run/ptp4l-ptp-fh
# srw-rw---- ... /var/run/ptp4l-ptp-fh (a socket: without it, the pod does not start)
```

### Step 3: trial on port 5011 (controller)

No node has the label yet, so the first command starts no pod.

```bash
kubectl apply -f agent-trial.yaml
# namespace/ocloud-telemetry created
# configmap/ocloud-telemetry-nodes created
# daemonset.apps/ocloud-telemetry-agent created
```

Find a namespace that has the pull secret. The command shows names only:

```bash
kubectl get secret -A --field-selector metadata.name=regcred
# <namespace>   regcred   kubernetes.io/dockerconfigjson   1   <age>
```

Copy the pull secret. The command does not print its content:

```bash
kubectl -n <namespace> get secret regcred -o yaml | sed -e 's/^  namespace: .*/  namespace: ocloud-telemetry/' -e '/^  uid:/d' -e '/^  resourceVersion:/d' -e '/^  creationTimestamp:/d' | kubectl apply -f -
# secret/regcred created
```

Create the token Secret, then delete the copy of the token on the controller:

```bash
kubectl -n ocloud-telemetry create secret generic ocloud-telemetry-token --from-file=token=$HOME/.ocloud-agent-token && shred -u ~/.ocloud-agent-token
# secret/ocloud-telemetry-token created
```

```bash
kubectl label node joule ocloud-telemetry=enabled
# node/joule labeled
```

```bash
kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
# daemon set "ocloud-telemetry-agent" successfully rolled out
```

```bash
kubectl -n ocloud-telemetry logs ds/ocloud-telemetry-agent
# ... version <commit>, node joule, sampling: rapl, threads
# ... serving on 0.0.0.0:5011
```

The log must not contain `collector rapl SKIPPED`.

```bash
kubectl -n ocloud-telemetry exec ds/ocloud-telemetry-agent -- python3 -c "import os; print(sorted(os.sched_getaffinity(0)))"
# the platform CPUs. An odd CPU from 3 to 31 means that the label does not pin the pod.
```

From the KVM:

```bash
curl -s -m 5 http://<joule-address>:5011/healthz
# {"ok": true, ..., "version": "<commit>", "node": "joule", ...}
```

```bash
curl -s -m 5 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://<joule-address>:5011/catalog | python3 -c 'import json,sys; [print(m["id"], m["available"], m["reason"]) for m in json.load(sys.stdin)["measurements"]]'
# energy.package True
# energy.dram True
# ...
```

```bash
curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://<joule-address>:5011/health | python3 -c 'import json,sys; print(json.load(sys.stdin)["ptp"])'
# {..., 'master_offset_ns': <number>, ...}
# "no answer from ptp4l" means that the PTP offset is unknown. It does not stop the trial.
```

If port 5011 does not answer, a firewall of the platform can be the cause (assumed). Then run these commands on joule with `localhost`.

If `energy.package` is `False`, stop: remove the label as in section 3, step 1, and report the reason text. The old agent was not touched.

### Step 4: change to port 5010

On the KVM, check that the old agent has no active run:

```bash
curl -s -m 10 http://<joule-address>:5010/experiment/status | head -c 40
# {"active":false, ...
```

On joule, stop the old agent. This is the only host change. Do not delete or edit the unit file or the code folder.

```bash
sudo systemctl disable --now ocloud-telemetry-agent
# Removed /etc/systemd/system/multi-user.target.wants/ocloud-telemetry-agent.service.
# (no output if the unit was already disabled)
```

On the controller:

```bash
kubectl apply -f agent-base.yaml
# daemonset.apps/ocloud-telemetry-agent configured
```

```bash
kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
# daemon set "ocloud-telemetry-agent" successfully rolled out
```

### Step 5: final check (KVM)

```bash
curl -s -m 5 http://<joule-address>:5010/healthz
# {"ok": true, ..., "version": "<commit>", "node": "joule", ..., "auth_required": false}
```

## 3. Rollback on joule

1. On the controller, remove the label. The pod stops, and a run in progress gets its summary.

   ```bash
   kubectl label node joule ocloud-telemetry-
   # node/joule unlabeled
   ```

   ```bash
   kubectl -n ocloud-telemetry get pods -o wide
   # no pod on joule
   ```

2. On joule, start the old agent again.

   ```bash
   sudo systemctl enable --now ocloud-telemetry-agent
   # (no output, or "Created symlink ...")
   ```

3. On the KVM, check it. The old agent reports no version.

   ```bash
   curl -s -m 5 http://<joule-address>:5010/healthz
   # {"ok":true,"ts":<unix s>}
   ```

## 4. kepler (separate and optional)

kepler has no agent today (Ravi, 2026-12-14). Do these steps only when joule works.

1. On kepler, check the paths. If one is missing, the pod does not start.

   ```bash
   ls -ld /mnt/debugging-logs/runs /var/run/ptp4l-ptp-fh
   # drwx... /mnt/debugging-logs/runs
   # srw-... /var/run/ptp4l-ptp-fh
   ```

2. On the controller, set the label.

   ```bash
   kubectl label node kepler ocloud-telemetry=enabled
   # node/kepler labeled
   ```

3. On the KVM, check `http://<kepler-address>:5010/healthz`. It must show `"node": "kepler"`.

The VF index, the PTP domain and the path of the gNB configuration are unknown. Their values are empty, and health is off. The token is required on kepler from the start.

## 5. Update to a new image

Use these steps when the DaemonSet already runs. A trial on port 5011 is not necessary. The update ends an active run and clears the 6 h in memory, so do not start it during a test run.

Compression is off on both nodes at the start (TD61). Before you set `RUNS_COMPRESS_AFTER_DAYS=30`, do the check of the mirror in [tracker.md](../tracker.md), section 3. One minute after the next start, the agent then compresses every closed run that ended more than 30 days ago. The shipper does not copy archives. The rules are in [run-a-measurement.md](run-a-measurement.md), section 11.

1. On the KVM, build and push the image and write the manifest: section 2, step 1, without the token commands. Then copy the manifest:

   ```bash
   scp ~/agent-base.yaml <user>@<controller>:
   # agent-base.yaml  100% ...
   ```

2. On the KVM, check that no run is active:

   ```bash
   curl -s -m 10 http://<joule-address>:5010/experiment/status | head -c 40
   # {"active": false, ...
   ```

3. On the controller, save the manifest in use and show the tag. Keep this file for the rollback.

   ```bash
   kubectl -n ocloud-telemetry get ds/ocloud-telemetry-agent cm/ocloud-telemetry-nodes -o yaml > ~/agent-before-update.yaml; grep 'image: ' ~/agent-before-update.yaml
   # image: bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:<old commit>
   ```

4. On the controller, apply the new manifest. It changes the ConfigMap and the image, and the pods start again.

   ```bash
   kubectl apply -f ~/agent-base.yaml && kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
   # configmap/ocloud-telemetry-nodes configured
   # daemonset.apps/ocloud-telemetry-agent configured
   # daemon set "ocloud-telemetry-agent" successfully rolled out
   ```

5. On the KVM, check the version, and after two minutes the retention:

   ```bash
   curl -s -m 5 http://<joule-address>:5010/healthz
   # {"ok": true, ..., "version": "<new commit>", "node": "joule", ...}
   ```

   ```bash
   curl -s -m 10 http://<joule-address>:5010/health | python3 -c 'import json,sys; print(json.load(sys.stdin)["run_retention"])'
   # {'enabled': True, 'max_mb': 2048.0, 'compress_after_days': 0.0, 'actions': [], 'last_pass_utc': '<time>', ...}
   ```

If `AUTH_REQUIRED` is true on the node, add the token header as in section 2, step 3.

**Rollback.** On the controller, set the old image tag. The old agent ignores the new settings.

```bash
kubectl -n ocloud-telemetry set image ds/ocloud-telemetry-agent agent=bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:<old commit> && kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
# daemonset.apps/ocloud-telemetry-agent image updated
# daemon set "ocloud-telemetry-agent" successfully rolled out
```

Compressed runs stay compressed. Unpack them with `tar` if you need them.

## 6. Change of a setting

Change `deploy/base/nodes.yaml`, write the manifest again as in step 1, and apply it. Then start the pods again, because a pod reads its file only at the start:

```bash
kubectl -n ocloud-telemetry rollout restart ds/ocloud-telemetry-agent
# daemonset.apps/ocloud-telemetry-agent restarted
```

A restart ends the active run and clears the 6 h in memory. Do not restart during a test run.

Order of the sources: process environment, then the file `<NODE_CONFIG_DIR>/<NODE_NAME>.env`, then the default of the code.

| Variable | Default | Meaning |
|---|---|---|
| `NODE_NAME` | host name | Node name in the API and the manifest |
| `NODE_CONFIG_DIR` | empty | Folder of the settings files |
| `SAMPLE_INTERVAL` | 1.0 | Seconds between two samples |
| `RETENTION_S` | 21600 | Seconds of energy data in memory. It has no effect on run files. |
| `RUNS_DIR` | `/mnt/debugging-logs/runs` | Output folder |
| `POWERCAP_ROOT` | `/sys/class/powercap` | Folder of the RAPL files |
| `GNB_COMM` | `gnb,nr-softmodem` | Process names of a monolithic gNB |
| `GNB_ROLES` | empty | Roles of a split gNB: see [run-a-measurement.md](run-a-measurement.md), section 5 |
| `ROLE_REFRESH_S` | 5 | Seconds between two searches for role processes |
| `PMU_OWNER_COMMS` | `nr-softmodem,nr-cuup` | gNB processes that use the PMU themselves |
| `PMU_SHARED_COMMS` | `gnb,odu,ocuup,ocucp` | gNB processes that allow perf and uncore |
| `MIN_SAMPLES` | 3 | Minimum samples of a complete run |
| `RUNS_MAX_MB` | 2048 | Size limit of the run folder in MB. 0 turns it off. |
| `RUNS_COMPRESS_AFTER_DAYS` | 30. The ConfigMap sets 0. | Days from the end of a run to its compression. 0 turns it off. |
| `GNB_CONFIG_PATH` | `/mnt/debugging-logs/gnb-config.yml` | Configuration file to archive |
| `ENABLE_PERF`, `ENABLE_UNCORE` | false | `serve`: a run can ask for them. `once`: they run. |
| `PERF_WINDOW`, `UNCORE_WINDOW` | 1 | Seconds for each PMU window |
| `UNCORE_PROBE` | false | UPI and AVX-512 counters |
| `ENABLE_THREADS`, `ENABLE_CPUFREQ`, `ENABLE_NUMA`, `ENABLE_HEALTH` | true | Other collectors |
| `THREAD_MIN_PCT` | 0 | Hide threads below this CPU share |
| `WATCH_PCI` | empty | PCI device for the NUMA check |
| `HEALTH_INTERVAL` | 120 | Seconds between two health checks |
| `PTP_SOCK`, `PTP_DOMAIN`, `PTP_GM_IDENTITY` | empty | PTP check |
| `PTP_CLIENT_DIR` | empty | Folder for the socket of `pmc`. The DaemonSet sets `/run/ocloud-telemetry`. |
| `CLOCK_SOURCE` | `unknown` | Text for `/catalog` |
| `FH_IFACE`, `FH_VF` | empty | Fronthaul port and VF index |
| `REDFISH_URL`, `REDFISH_USER`, `REDFISH_PASSWORD`, `REDFISH_CHASSIS` | empty, chassis 1 | Redfish on a node that reaches its BMC |
| `REDFISH_VERIFY_TLS` | true | Verify the certificate of the BMC |
| `REDFISH_CA_FILE` | empty | Certificate of the BMC or of its CA |
| `API_HOST`, `API_PORT` | 0.0.0.0, 5010 | REST API. A new port also needs a change of the probe. |
| `AUTH_REQUIRED` | true | Token check (TD57) |
| `AUTH_TOKEN_FILE` | empty | File with the token |

## 7. Known limits

| Limit | Effect |
|---|---|
| The PTP socket is mounted as one file | After a restart of `ptp4l`, the mount is dead until the pod starts again (tested on the KVM, 2026-12-14). Until then, the PTP offset is unknown in `/health`. |
| The image has no `iptables-save`. The program also needs the capability `NET_ADMIN`, which can change the firewall (tested on the KVM, 2026-12-14). | No check of the firewall rules (TB19) |
| perf in the image is version 6.12, joule has kernel 6.6 | Generic events are expected to work (assumed). A detailed trial run settles it. |
| The read-only flag of `/sys` does not cover the file systems inside it (assumed) | The agent writes nothing there |

## 8. References

- `deploy/`, `Dockerfile`, `agent/config.py`.
- API: [agent-rest-api.md](../2-interfaces/agent-rest-api.md). Long-term plan: [deployment-plan.md](../1-overview/deployment-plan.md).
