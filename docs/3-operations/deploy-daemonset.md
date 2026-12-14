# Agent as a DaemonSet

**Purpose:** install, check, roll back and configure the agent on joule and kepler (TD58).
**Status:** in use on joule since 2026-12-14 11:58:43 UTC, version `b97eceb`, port 5010 (verified over REST). kepler has no agent. Ravi ran the steps. The lines after a command show the expected output, not a captured one.

Addresses and names are in [lab-parameters.md](lab-parameters.md). The old agent is the rollback on joule: see [host-service.md](host-service.md).

Each command block starts with the host that runs it. All `kubectl` steps run on the KVM, because its context `ravi-context` reaches the StarlingX cluster. Nothing goes to a controller.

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
| Label `app.starlingx.io/component: platform` | Run on platform CPUs (TD7). Confirmed on joule: see [architecture.md](../1-overview/architecture.md), section 6. |

## 2. Install on joule

### Step 1: image and manifests

**KVM**

```bash
# run from: ~/ocloud-telemetry-agent, on main after the merge
git status --short
# (no output: the image then holds only committed code)
TAG=$(git rev-parse --short HEAD); IMAGE=bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent; echo $TAG
# <commit>
docker build --build-arg VERSION=$TAG -t $IMAGE:$TAG .
# ... naming to <image>:<commit>
docker login bmw.ece.ntust.edu.tw
# Login Succeeded (it can ask for the password first)
```

**KVM** (the same shell)

```bash
docker push $IMAGE:$TAG
# <commit>: digest: sha256:...
for v in trial base; do docker run --rm -v "$PWD/deploy":/d:ro registry.k8s.io/kustomize/kustomize:v5.4.3 build /d/$v | sed "s/IMAGE_TAG/$TAG/" > ~/agent-$v.yaml; done; grep image: ~/agent-*.yaml
# two lines, both with the tag <commit>
kubectl config current-context
# ravi-context
```

Make the token once. The command does not print it:

**KVM**

```bash
(umask 077; openssl rand -hex 32 > ~/.ocloud-agent-token); wc -c ~/.ocloud-agent-token
# 65 /home/<user>/.ocloud-agent-token
```

### Step 2: checks on the node

The pod has no right to pass file permissions, so root must own these paths or they must be open to all.

**joule**

```bash
stat -c '%U %a %n' /mnt/debugging-logs /mnt/debugging-logs/runs /mnt/debugging-logs/gnb-config.yml
# root 755 /mnt/debugging-logs/runs (runs: owner root, or mode 777)
ls -l /var/run/ptp4l-ptp-fh
# srw-rw---- ... /var/run/ptp4l-ptp-fh (a socket: without it, the pod does not start)
```

If another user owns `runs` and others cannot write there, stop. The pod then needs the capability `DAC_OVERRIDE`.

### Step 3: trial on port 5011

No node has the label yet, so the first command starts no pod. It makes the namespace for the two secrets.

**KVM**

```bash
kubectl apply -f ~/agent-trial.yaml
# namespace/ocloud-telemetry created
# configmap/ocloud-telemetry-nodes created
# daemonset.apps/ocloud-telemetry-agent created
kubectl -n ocloud-telemetry create secret generic ocloud-telemetry-token --from-file=token=$HOME/.ocloud-agent-token
# secret/ocloud-telemetry-token created
```

Make the pull secret from the registry password. Do not copy `regcred` from another namespace: the password in `ravi-ns` was out of date on 2026-12-14.

**KVM**

```bash
read -rs -p "Registry password: " P; echo
# Registry password: (type it and press Enter: the input is not shown)
```

**KVM** (the same shell, after the password)

```bash
kubectl -n ocloud-telemetry create secret docker-registry regcred --docker-server=bmw.ece.ntust.edu.tw --docker-username=ravi --docker-password="$P"; unset P
# secret/regcred created
```

Start the trial pod:

**KVM**

```bash
kubectl label node joule ocloud-telemetry=enabled
# node/joule labeled
kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
# daemon set "ocloud-telemetry-agent" successfully rolled out
kubectl -n ocloud-telemetry logs ds/ocloud-telemetry-agent
# ... version <commit>, node joule, sampling: rapl, threads
# ... serving on 0.0.0.0:5011
kubectl -n ocloud-telemetry exec ds/ocloud-telemetry-agent -- python3 -c "import os; print(sorted(os.sched_getaffinity(0)))"
# [0, 1, 4, 8, 12] on joule: platform CPUs, no isolated DU CPU
```

The log must not contain `collector rapl SKIPPED`. An odd CPU from 3 to 31 in the last line means that the platform label does not pin the pod.

Check the API:

**KVM**

```bash
curl -s -m 5 http://<joule-address>:5011/healthz
# {"ok": true, ..., "version": "<commit>", "node": "joule", ...}
curl -s -m 5 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://<joule-address>:5011/catalog | python3 -c 'import json,sys; [print(m["id"], m["available"], m["reason"]) for m in json.load(sys.stdin)["measurements"]]'
# energy.package True
# energy.dram True
# ...
curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://<joule-address>:5011/health | python3 -c 'import json,sys; print(json.load(sys.stdin)["ptp"])'
# {..., 'master_offset_ns': <number>, ...}
```

If `energy.package` is `False`, stop: remove the label as in section 3, and report the reason text. The trial does not touch the old agent.

### Step 4: change to port 5010

**Keep this order.** The old agent must free port 5010 before you apply the base manifest. Section 7 gives the recovery.

1. Check that the old agent has no active run.

   **KVM**

   ```bash
   curl -s -m 10 http://<joule-address>:5010/experiment/status | head -c 40
   # {"active":false, ...
   ```

2. Stop the old agent. Do not delete or edit its unit file or its code folder.

   **joule**

   ```bash
   sudo systemctl disable --now ocloud-telemetry-agent
   # Removed /etc/systemd/system/multi-user.target.wants/ocloud-telemetry-agent.service.
   sudo ss -ltn 'sport = :5010'
   # only the header line: the port is free
   ```

3. Apply the base manifest.

   **KVM**

   ```bash
   kubectl apply -f ~/agent-base.yaml
   # daemonset.apps/ocloud-telemetry-agent configured
   kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
   # daemon set "ocloud-telemetry-agent" successfully rolled out
   curl -s -m 5 http://<joule-address>:5010/healthz
   # {"ok": true, ..., "version": "<commit>", "node": "joule", ..., "auth_required": false}
   ```

## 3. Rollback on joule

1. Remove the label. The pod stops, and a run in progress gets its summary.

   **KVM**

   ```bash
   kubectl label node joule ocloud-telemetry-
   # node/joule unlabeled
   kubectl -n ocloud-telemetry get pods -o wide
   # no pod on joule
   ```

2. Start the old agent again.

   **joule**

   ```bash
   sudo systemctl enable --now ocloud-telemetry-agent
   # (no output, or "Created symlink ...")
   ```

3. Check it. The old agent reports no version.

   **KVM**

   ```bash
   curl -s -m 5 http://<joule-address>:5010/healthz
   # {"ok":true,"ts":<unix s>}
   ```

## 4. kepler (separate and optional)

1. Check the paths. If one is missing, the pod does not start.

   **kepler**

   ```bash
   ls -ld /mnt/debugging-logs/runs /var/run/ptp4l-ptp-fh
   # drwx... /mnt/debugging-logs/runs
   # srw-... /var/run/ptp4l-ptp-fh
   ```

2. Set the label and check the agent.

   **KVM**

   ```bash
   kubectl label node kepler ocloud-telemetry=enabled
   # node/kepler labeled
   kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
   # daemon set "ocloud-telemetry-agent" successfully rolled out
   curl -s -m 5 http://<kepler-address>:5010/healthz
   # {"ok": true, ..., "node": "kepler", ...}
   ```

The VF index, the PTP domain and the path of the gNB configuration are unknown. Their values are empty, and health is off. The token is required on kepler from the start.

## 5. Update to a new image

A trial on port 5011 is not necessary. The update ends an active run and clears the 6 h in memory, so do not start it during a test run.

Compression is off on both nodes at the start (TD61). Before you set `RUNS_COMPRESS_AFTER_DAYS=30`, do the check of the mirror in [tracker.md](../tracker.md), section 3. One minute after the next start, the agent then compresses every closed run that ended more than 30 days ago. The shipper does not copy archives. The rules are in [run-a-measurement.md](run-a-measurement.md), section 11.

1. Build and push the image and write the manifests: section 2, step 1, without the token.

2. Save the state in use, then apply the new manifest.

   **KVM**

   ```bash
   curl -s -m 10 http://<joule-address>:5010/experiment/status | head -c 40
   # {"active": false, ...
   kubectl -n ocloud-telemetry get ds/ocloud-telemetry-agent cm/ocloud-telemetry-nodes -o yaml > ~/agent-before-update.yaml; grep 'image: ' ~/agent-before-update.yaml
   # image: <image>:<old commit>
   kubectl apply -f ~/agent-base.yaml && kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
   # daemonset.apps/ocloud-telemetry-agent configured
   # daemon set "ocloud-telemetry-agent" successfully rolled out
   ```

3. Check the version, and after two minutes the retention.

   **KVM**

   ```bash
   curl -s -m 5 http://<joule-address>:5010/healthz
   # {"ok": true, ..., "version": "<new commit>", "node": "joule", ...}
   curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://<joule-address>:5010/health | python3 -c 'import json,sys; print(json.load(sys.stdin)["run_retention"])'
   # {'enabled': True, 'max_mb': 2048.0, 'compress_after_days': 0.0, 'actions': [], 'last_pass_utc': '<time>', ...}
   ```

**Rollback.** Set the old image tag:

**KVM**

```bash
kubectl -n ocloud-telemetry set image ds/ocloud-telemetry-agent agent=bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:<old commit> && kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
# daemonset.apps/ocloud-telemetry-agent image updated
# daemon set "ocloud-telemetry-agent" successfully rolled out
```

Compressed runs stay compressed. Unpack them with `tar` if you need them.

## 6. Change of a setting

Change `deploy/base/nodes.yaml`, write the manifest again as in step 1, and apply it. Then start the pods again, because a pod reads its file only at the start:

**KVM**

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

## 7. Troubleshooting

| Symptom | Cause and action |
|---|---|
| The pod restarts again and again. Its log shows `[Errno 98] Address already in use`. | The old agent still holds port 5010. Stop it on joule (section 2, step 4), then delete the pod with the command below. The DaemonSet makes a new one. |
| `failed to fetch oauth token: 401 UNAUTHORIZED` when the node pulls the image | The password in `regcred` is wrong or out of date. Delete this secret in `ocloud-telemetry` only, and make it again as in section 2, step 3. Then delete the pod. |
| Port 5011 or 5010 does not answer from the KVM | A firewall of the platform can be the cause (assumed). Run the same `curl` on joule with `localhost`. |
| `no answer from ptp4l` in `/health` | The PTP offset is unknown. If `ptp4l` started again, start the pod again: see section 8. |
| `gnb_config_archived` is `false` in the answer of a start | The gNB configuration is missing, or the pod cannot read it. The run continues. |

**KVM**

```bash
kubectl -n ocloud-telemetry delete pod -l app=ocloud-telemetry-agent
# pod "ocloud-telemetry-agent-<id>" deleted
```

This command restarts the agent on every labelled node.

## 8. Known limits

| Limit | Effect |
|---|---|
| The PTP socket is mounted as one file | After a restart of `ptp4l`, the mount is dead until the pod starts again (tested on the KVM, 2026-12-14). Until then, the PTP offset is unknown in `/health`. |
| The image has no `iptables-save`. The program also needs the capability `NET_ADMIN`, which can change the firewall (tested on the KVM, 2026-12-14). | No check of the firewall rules (TB19) |
| The platform CPUs of joule include CPU 1 on socket 1 | A part of the cost of the agent is in the energy of package-1 |
| perf in the image is version 6.12, joule has kernel 6.6 | Generic events are expected to work (assumed). A detailed trial run settles it. |
| The read-only flag of `/sys` does not cover the file systems inside it (assumed) | The agent writes nothing there |

## 9. References

- `deploy/`, `Dockerfile`, `agent/config.py`.
- API: [agent-rest-api.md](../2-interfaces/agent-rest-api.md). Long-term plan: [deployment-plan.md](../1-overview/deployment-plan.md).
