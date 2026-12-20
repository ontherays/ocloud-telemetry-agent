# Agent as a DaemonSet

**Purpose:** install, check, roll back and configure the agent on joule and kepler (TD58).

> **Notice.** Since 2026-12-17 the agent runs as the StarlingX application `ocloud-telemetry`, and the DaemonSet belongs to Helm. Do not change the image or apply manifests with `kubectl`. Change the image with the new-tag part of [starlingx-app.md](starlingx-app.md), section 7. Use this guide only for the rollback of [starlingx-app.md](starlingx-app.md), section 8. Section 5.3 stays as the record of the kubectl rollout.
**Status:** Not in use since 2026-12-17 10:56 UTC (replaced by the StarlingX application). Last kubectl version `2f030d1`, port 5010, from 2026-12-17 (verified over REST, section 5.3). Before it: `f345716` since 2026-12-15 (section 5.1). The first versions were `b97eceb` on joule (2026-12-14) and on kepler (2026-12-15). Ravi ran the steps. The lines after a command show the expected output, not a captured one.

The old agent is the rollback on joule: see [host-service.md](host-service.md).

Each command block starts with the host that runs it. All `kubectl` steps run on the KVM, because its context `ravi-context` reaches the StarlingX cluster. Nothing goes to a controller.

## 0. Variables

Run this block first, in every new shell on the KVM. The values come from [lab-parameters.md](lab-parameters.md).

**KVM**

```bash
GALILEO=192.168.8.35; JOULE=192.168.206.82; KEPLER=192.168.206.238   # lab addresses. Expected: no output
```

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
| `/mnt/debugging-logs/runs`, read-write | Run files. Kubernetes makes the folder if it is missing. The agent reads no other file of `/mnt/debugging-logs` (TD65). |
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
# COMMIT
docker build --build-arg VERSION=$TAG -t $IMAGE:$TAG .
# ... naming to bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:COMMIT
docker login bmw.ece.ntust.edu.tw
# Login Succeeded (it can ask for the password first)
```

**KVM** (the same shell)

```bash
docker push $IMAGE:$TAG
# COMMIT: digest: sha256:...
for v in trial base; do docker run --rm -v "$PWD/deploy":/d:ro registry.k8s.io/kustomize/kustomize:v5.4.3 build /d/$v | sed "s/IMAGE_TAG/$TAG/" > ~/agent-$v.yaml; done; grep image: ~/agent-*.yaml
# two lines, both with the tag COMMIT
kubectl config current-context
# ravi-context
```

Make the token once. The command does not print it:

**KVM**

```bash
(umask 077; openssl rand -hex 32 > ~/.ocloud-agent-token); wc -c ~/.ocloud-agent-token
# 65 /home/USER/.ocloud-agent-token
```

### Step 2: checks on the node

The pod has no right to pass file permissions, so root must own these paths or they must be open to all.

**joule**

```bash
stat -c '%U %a %n' /mnt/debugging-logs /mnt/debugging-logs/runs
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
# ... version COMMIT, node joule, sampling: rapl, threads
# ... serving on 0.0.0.0:5011
kubectl -n ocloud-telemetry exec ds/ocloud-telemetry-agent -- python3 -c "import os; print(sorted(os.sched_getaffinity(0)))"
# [0, 1, 4, 8, 12] on joule: platform CPUs, no isolated DU CPU
```

The log must not contain `collector rapl SKIPPED`. An odd CPU from 3 to 31 in the last line means that the platform label does not pin the pod.

Check the API:

**KVM**

```bash
curl -s -m 5 http://$JOULE:5011/healthz
# {"ok": true, ..., "version": "COMMIT", "node": "joule", ...}
curl -s -m 5 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$JOULE:5011/catalog | python3 -c 'import json,sys; [print(m["id"], m["available"], m["reason"]) for m in json.load(sys.stdin)["measurements"]]'
# energy.package True
# energy.dram True
# ...
curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$JOULE:5011/health | python3 -c 'import json,sys; print(json.load(sys.stdin)["ptp"])'
# {..., 'master_offset_ns': N, ...}
```

If `energy.package` is `False`, stop: remove the label as in section 3, and report the reason text. The trial does not touch the old agent.

### Step 4: change to port 5010

**Keep this order.** The old agent must free port 5010 before you apply the base manifest. Section 7 gives the recovery.

1. Check that the old agent has no active run.

   **KVM**

   ```bash
   curl -s -m 10 http://$JOULE:5010/experiment/status | head -c 40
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
   curl -s -m 5 http://$JOULE:5010/healthz
   # {"ok": true, ..., "version": "COMMIT", "node": "joule", ..., "auth_required": false}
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
   curl -s -m 5 http://$JOULE:5010/healthz
   # {"ok":true,"ts":UNIX_S}
   ```

## 4. kepler

**Done on 2026-12-15** by Ravi. Same image `b97eceb`, no new build. Ravi runs all steps on the KVM. No step runs on kepler, and no step touches the RU, the DGX Spark, ran-ctl, Aerial or a host configuration.

| Item | Value on kepler |
|---|---|
| Settings | `kepler.env` in `deploy/base/nodes.yaml`: VF 2 of `enp202s0f1`, PTP domain 24, health on, token required, no gNB configuration archive |
| Run folder | `/mnt/debugging-logs/runs` does not exist (Ravi, 2026-12-15). The kubelet makes it at the first start (`DirectoryOrCreate`), mode 755. The owner is the kubelet user, root (assumed). |
| Access to the run files | The agent runs as root and writes folders with mode 755 and files with mode 644, so a later shipper can read them over SSH |
| Shipper | Source kepler on galileo since 2026-12-15 (Ravi): see [influx-shipper.md](influx-shipper.md), section 4.10 |
| Result of step 4.3 (Ravi, 2026-12-15) | Pod Running. Log: `version b97eceb, node kepler, sampling: rapl, threads`. CPU affinity `[0, 1, 4, 8, 12]`: no isolated DU CPU. CPU 1 is on socket 1, the DU socket, as on joule. |
| Smoke test from the KVM (2026-12-15) | Passed: see section 4.5 |

**The apply restarts the joule pod**, because the type of the `runs` volume changes in the pod template. The restart ends an active run on joule and clears its 6 h in memory. Do it only when no test runs.

### 4.1 Checks and manifest

**KVM**

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # ETHOS job lock. Expected: {"held": false, ...}. If true, wait until the job ends.
cd ~/ocloud-telemetry-agent && git status --short && git branch --show-current   # clone on main after the merge. Expected: main
docker run --rm -v "$PWD/deploy":/d:ro registry.k8s.io/kustomize/kustomize:v5.4.3 build /d/base | sed "s/IMAGE_TAG/b97eceb/" > ~/agent-base.yaml; grep 'image:' ~/agent-base.yaml   # render with the image in use. Expected: image: bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:b97eceb
kubectl config current-context   # cluster. Expected: ravi-context
kubectl -n ocloud-telemetry get ds/ocloud-telemetry-agent cm/ocloud-telemetry-nodes -o yaml > ~/agent-before-kepler.yaml; grep 'image: ' ~/agent-before-kepler.yaml   # backup of the state in use. Expected: image: bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:b97eceb
kubectl diff -f ~/agent-base.yaml   # preview, changes nothing. Expected: only the kepler.env lines and "type: DirectoryOrCreate"
curl -s -m 10 http://$JOULE:5010/experiment/status | head -c 40   # no run on joule. Expected: {"active": false, ...
```

### 4.2 Apply and label

**KVM**

```bash
kubectl apply -f ~/agent-base.yaml   # new ConfigMap and DaemonSet. Expected: configmap/... configured, daemonset.apps/... configured
kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s   # the joule pod starts again. Expected: daemon set "ocloud-telemetry-agent" successfully rolled out
curl -s -m 5 http://$JOULE:5010/healthz   # joule is back. Expected: {"ok": true, ..., "version": "b97eceb", "node": "joule", "uptime_s": N, ...}
kubectl label node kepler ocloud-telemetry=enabled   # start the kepler pod. Expected: node/kepler labeled
kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s   # Expected: daemon set "ocloud-telemetry-agent" successfully rolled out
kubectl -n ocloud-telemetry get pods -o wide   # Expected: two pods Running, one on joule and one on kepler
```

### 4.3 Checks of the kepler pod

`ds/` in a command picks any pod, so these commands name the kepler pod.

**KVM**

```bash
POD=$(kubectl -n ocloud-telemetry get pod -l app=ocloud-telemetry-agent --field-selector spec.nodeName=kepler -o name); echo $POD   # Expected: pod/ocloud-telemetry-agent-ID
kubectl -n ocloud-telemetry logs $POD   # start log. Expected: ... version b97eceb, node kepler, sampling: rapl, threads ... serving on 0.0.0.0:5010
kubectl -n ocloud-telemetry exec $POD -- python3 -c "import os; print(sorted(os.sched_getaffinity(0)))"   # CPU affinity. Expected: platform CPUs only, none of 3, 5, ..., 31
curl -s -m 5 http://$KEPLER:5010/healthz   # REST API from the KVM. Expected: {"ok": true, ..., "version": "b97eceb", "node": "kepler", ..., "auth_required": true}
```

Stop and do the rollback if the log contains `collector rapl SKIPPED`, or if the affinity holds an odd CPU from 3 to 31. If the last command gets no answer, report it and change nothing.

### 4.4 Rollback

**KVM**

```bash
kubectl label node kepler ocloud-telemetry-   # stop the kepler pod. Expected: node/kepler unlabeled
kubectl -n ocloud-telemetry get pods -o wide   # Expected: one pod, on joule
```

The run folder on kepler stays. The joule pod keeps the new manifest, which works on joule as before.

### 4.5 Smoke test result

Run from the KVM on 2026-12-15 over REST, with the token. Evidence: `~/o2-evidence/2026-12-15-telemetry-kepler/` on the KVM.

| Check | Result |
|---|---|
| `/healthz` | `node` kepler, `version` b97eceb, `auth_required` true. Without the token, `/catalog` gives 401. |
| `/catalog` | Clock source PTP. All light and detailed IDs available, except `power.platform_redfish` (`REDFISH_URL` is not set). |
| `/health` | `ok` true, no issues. PTP offset -2 ns, `sync_ok` true. VF 2 of `enp202s0f1` link up, `tx_dropped` 0. Run retention on, 2048 MB, compression 0. |
| `/window`, last 60 s | package-0 63.79 W, package-1 63.88 W, dram 2.60 W and 2.84 W. 60 samples, coverage 1.0, `role_missing` (no gNB process). |
| Light run `20261215T032007Z-kepler-smoke-5ed4e2` | 30.2 s, 29 samples, complete. `power.csv` 116 rows, `cores.csv` 928 rows. Window: package-0 63.72 W, package-1 63.87 W, coverage 1.0. |
| Clock | Agent ahead of the KVM by 0.017 s, round trip about 1 ms |

The run has the neutral label `kepler-smoke` (accepted by Ravi). The agent checks only the names `gnb` and `nr-softmodem`, so it cannot exclude a split gNB, and the label is not `A_no_gnb`. The run also shows that the kubelet made the run folder and that the agent can write there.

## 5. Update to a new image

A trial on port 5011 is not necessary. The update ends an active run on joule and kepler, and clears the 6 h in memory. Do not start it during a test run.

The image of branch `ethos-ids-and-config-archive-removal` also removes `GNB_CONFIG_PATH` from the ConfigMap and the read-only mount of `/mnt/debugging-logs` from the DaemonSet (TD65). `kubectl apply` makes both changes.

Compression is off on both nodes at the start (TD61). Before you set `RUNS_COMPRESS_AFTER_DAYS=30`, do the check of the mirror in [tracker.md](../tracker.md), section 3. One minute after the next start, the agent then compresses every closed run that ended more than 30 days ago. The shipper does not copy archives. The rules are in [run-a-measurement.md](run-a-measurement.md), section 11.

1. Build and push the image and write the manifests: section 2, step 1, without the token.

2. Save the state in use, then apply the new manifest.

   **KVM**

   ```bash
   curl -s -m 5 http://127.0.0.1:8081/lock   # ETHOS job lock. Expected: {"held": false, ...}. If true, wait until the job ends.
   for h in $JOULE $KEPLER; do curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$h:5010/experiment/status | head -c 40; echo; done
   # {"active": false, ...   (two lines, joule then kepler)
   kubectl -n ocloud-telemetry get ds/ocloud-telemetry-agent cm/ocloud-telemetry-nodes -o yaml > ~/agent-before-update.yaml; grep 'image: ' ~/agent-before-update.yaml
   # image: bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:OLD_COMMIT
   kubectl apply -f ~/agent-base.yaml && kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
   # daemonset.apps/ocloud-telemetry-agent configured
   # daemon set "ocloud-telemetry-agent" successfully rolled out
   ```

3. Check the version on both nodes, and after two minutes the retention.

   **KVM**

   ```bash
   for h in $JOULE $KEPLER; do curl -s -m 5 http://$h:5010/healthz; echo; done
   # {"ok": true, ..., "version": "NEW_COMMIT", "node": "joule", ...}
   # {"ok": true, ..., "version": "NEW_COMMIT", "node": "kepler", ...}
   for h in $JOULE $KEPLER; do curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$h:5010/health | python3 -c 'import json,sys; print(json.load(sys.stdin)["run_retention"])'; done
   # {'enabled': True, 'max_mb': 2048.0, 'compress_after_days': 0.0, 'actions': [], 'last_pass_utc': 'TIME', ...}   (two lines)
   ```

**Rollback.** Set the old image tag:

**KVM**

```bash
OLD_TAG=$(grep -o 'ocloud-telemetry-agent:[0-9a-f]*' ~/agent-before-update.yaml | head -1 | cut -d: -f2); echo $OLD_TAG
# OLD_COMMIT, the tag saved in step 2
kubectl -n ocloud-telemetry set image ds/ocloud-telemetry-agent agent=bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:"${OLD_TAG:?no saved tag}" && kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s
# daemonset.apps/ocloud-telemetry-agent image updated
# daemon set "ocloud-telemetry-agent" successfully rolled out
```

Compressed runs stay compressed. Unpack them with `tar` if you need them.

### 5.1 Result of the update to `f345716`

| Check (Ravi, 2026-12-15) | Result |
|---|---|
| Apply | `kubectl apply` of the base manifest from the KVM |
| Pods | Running on joule and kepler |
| `/healthz` | `version` `f345716` on both nodes. `auth_required` true on kepler, false on joule. |

### 5.2 Metrics check after an image with `/metrics`

Run this after the update of section 5 to an image that has `/metrics` (TD81). It reads two scrapes 60 s apart. Then it asks `/window` for the same span, from the newest sample time of each scrape. The two package energies must agree within 1 %. Run it once with `$JOULE` and once with `$KEPLER`.

**KVM**

```bash
curl -s -m 5 -o /dev/null -w '%{http_code}\n' http://"$JOULE":5010/metrics   # without the token. Expected: 401
curl -s -m 5 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://"$JOULE":5010/metrics | grep -c '^ocloud_telemetry_rapl_energy_joules_total'   # Expected: 4 (2 sockets, package and dram)
python3 - "$JOULE":5010 60 ~/.ocloud-agent-token <<'EOF'   # Expected after 60 s: span about 60 s, ratio 0.99 to 1.01, coverage 1.0
import json, os, re, sys, time, urllib.request
host, wait = sys.argv[1], float(sys.argv[2])
token = open(os.path.expanduser(sys.argv[3])).read().strip()
def get(path):
    req = urllib.request.Request("http://%s%s" % (host, path), headers={"Authorization": "Bearer " + token})
    return urllib.request.urlopen(req, timeout=20).read().decode()
def scrape():
    text = get("/metrics")
    joules = sum(float(v) for v in re.findall(r'^ocloud_telemetry_rapl_energy_joules_total\{[^}]*domain="package"\} (\S+)$', text, re.M))
    newest = float(re.search(r'^ocloud_telemetry_rapl_last_sample_timestamp_seconds\{[^}]*\} (\S+)$', text, re.M).group(1))
    return newest, joules
t1, e1 = scrape(); time.sleep(wait); t2, e2 = scrape()
w = json.loads(get("/window?from=%.3f&to=%.3f&measurements=energy.package" % (t1, t2)))
window_j = sum(r["energy_j"] for r in w["energy"])
print("span %.1f s, metrics %.2f J, window %.2f J, ratio %.4f, coverage %s" % (t2 - t1, e2 - e1, window_j, (e2 - e1) / window_j, w["coverage"]))
EOF
```

The same script ran against a fake node on the KVM on 2026-12-17 with a 10 s span: ratio 1.0000, coverage 1.0.

### 5.3 Rollout record, 2026-12-17

Ravi updated joule and kepler from `f345716` to the image with `/metrics` on 2026-12-17, with the steps of section 5.

| Check (Ravi, 2026-12-17) | Result |
|---|---|
| Image | `bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:2f030d1`, digest `sha256:20797a93a74986e6020cb454a782a673947913a0120e2d509cb4796730888298` (`docker image inspect` on the KVM) |
| Previous image | `f345716`. A backup of the previous DaemonSet was saved to `~/agent-before-update.yaml` before the change. |
| Difference to the running objects | Only the image line of the DaemonSet |
| Apply | `kubectl apply` reported the DaemonSet as configured. The rollout completed. |
| Pods | Running on joule and kepler, 0 restarts |
| `/healthz` | `version` `2f030d1` and `auth_required` true on both nodes |
| `/metrics` without the token | 401 on both nodes |
| `/metrics` with the token | 4 lines of `ocloud_telemetry_rapl_energy_joules_total` on each node |

Section 5.2 check, package energy over a 60 s span from two `/metrics` scrapes, against `/window` for the same span. Recorded in the session report; raw output not kept.

| Node | Address | Span | `/metrics` | `/window` | Ratio | Coverage |
|---|---|---|---|---|---|---|
| joule | 192.168.206.82 | 60.0 s | 7841.66 J | 7841.66 J | 1.0000 | 1.0 |
| kepler | 192.168.206.238 | 60.0 s | 7659.33 J | 7659.33 J | 1.0000 | 1.0 |

The counter and the window come from the same samples, so the match is exact. The idle package power is about 131 W on joule and 128 W on kepler.

Run the section 5.2 check only after `/healthz` shows the new version. On the old image the `/metrics` check fails, and this is not a fault of the agent.

Rollback to the previous image:

**KVM**

```bash
kubectl -n ocloud-telemetry set image ds/ocloud-telemetry-agent agent=bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:f345716
```

## 6. Change of a setting

Change `deploy/base/nodes.yaml`, write the manifest again as in step 1, and apply it. Then start the pods again, because a pod reads its file only at the start:

**KVM**

```bash
kubectl -n ocloud-telemetry rollout restart ds/ocloud-telemetry-agent
# daemonset.apps/ocloud-telemetry-agent restarted
```

A restart ends the active run and clears the 6 h in memory. Do not restart during a test run.

Order of the sources: process environment, then the file `NODE_CONFIG_DIR/NODE_NAME.env`, then the default of the code.

| Variable | Default | Meaning |
|---|---|---|
| `NODE_NAME` | host name | Node name in the API and the manifest |
| `NODE_CONFIG_DIR` | empty | Folder of the settings files |
| `SAMPLE_INTERVAL` | 1.0 | Seconds between two samples |
| `RETENTION_S` | 21600 | Seconds of energy data in memory. It has no effect on run files. |
| `RUNS_DIR` | `/mnt/debugging-logs/runs` | Output folder |
| `POWERCAP_ROOT` | `/sys/class/powercap` | Folder of the RAPL files |
| `GNB_COMM` | `gnb,nr-softmodem` | Process names of a gNB. With this value, the agent reports the roles `cu`, `du` and `gnb` |
| `GNB_ROLES` | empty | Other roles than the default: see [run-a-measurement.md](run-a-measurement.md), section 5 |
| `ROLE_REFRESH_S` | 5 | Seconds between two searches for role processes |
| `PMU_OWNER_COMMS` | `nr-softmodem,nr-cuup` | gNB processes that use the PMU themselves |
| `PMU_SHARED_COMMS` | `gnb,odu,ocuup,ocucp` | gNB processes that allow perf and uncore |
| `MIN_SAMPLES` | 3 | Minimum samples of a complete run |
| `RUNS_MAX_MB` | 2048 | Size limit of the run folder in MB. 0 turns it off. |
| `RUNS_COMPRESS_AFTER_DAYS` | 30. The ConfigMap sets 0. | Days from the end of a run to its compression. 0 turns it off. |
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

### 6.1 Token check on joule (TB43)

**Done on 2026-12-16** by Ravi: result in section 6.2. `joule.env` has no `AUTH_REQUIRED=false`, so the code default `true` applies (TD72). ETHOS sends the token to joule and kepler. The steps change only the ConfigMap and restart only the joule pod. The kepler pod keeps running. Run them on `main` after the merge, after the variables block of section 0.

**KVM**

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # ETHOS job lock. Expected: {"held": false, ...}. If true, wait until the job ends.
curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$JOULE:5010/experiment/status | head -c 40   # no active run on joule. Expected: {"active": false, ...
cd ~/ocloud-telemetry-agent && git status --short && grep -c AUTH_REQUIRED deploy/base/nodes.yaml   # Expected: no changes, then 1 (the kepler line)
kubectl -n ocloud-telemetry get cm/ocloud-telemetry-nodes -o yaml > ~/agent-nodes-before-tb43.yaml; grep AUTH_REQUIRED ~/agent-nodes-before-tb43.yaml   # backup. Expected: AUTH_REQUIRED=false and AUTH_REQUIRED=true
docker run --rm -v "$PWD/deploy":/d:ro registry.k8s.io/kustomize/kustomize:v5.4.3 build /d/base | sed "s/IMAGE_TAG/f345716/" > ~/agent-base.yaml; grep -c 'AUTH_REQUIRED' ~/agent-base.yaml; grep 'image:' ~/agent-base.yaml   # Expected: 1, then image: bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:f345716
kubectl apply -f ~/agent-base.yaml   # Expected: namespace unchanged, configmap/ocloud-telemetry-nodes configured, daemonset.apps/ocloud-telemetry-agent unchanged
POD=$(kubectl -n ocloud-telemetry get pod -l app=ocloud-telemetry-agent --field-selector spec.nodeName=joule -o name); echo $POD   # Expected: pod/ocloud-telemetry-agent-XXXXX (one name)
kubectl -n ocloud-telemetry delete "${POD:?no joule pod found}" && kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s   # the DaemonSet makes a new joule pod. Expected: pod "..." deleted, then successfully rolled out
```

Checks:

**KVM**

```bash
curl -s -m 5 http://$JOULE:5010/healthz   # Expected: {"ok": true, ..., "version": "f345716", "node": "joule", ..., "auth_required": true}
curl -s -m 5 -o /dev/null -w '%{http_code}\n' http://$JOULE:5010/catalog   # without the token. Expected: 401
curl -s -m 5 -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$JOULE:5010/catalog   # with the token. Expected: 200
curl -s -m 20 'http://127.0.0.1:8081/telemetry/catalog?config_id=ocudu-mono_swphy_pega_samsung_o5gs_joule' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["server"], d["agent_reachable"], d.get("reason", ""))'   # ETHOS reaches joule with its token. Expected: joule True
```

**Rollback.** Apply the saved ConfigMap, then restart the joule pod with the same two `POD` commands:

**KVM**

```bash
grep -v '^  resourceVersion:' ~/agent-nodes-before-tb43.yaml | kubectl apply -f -   # the saved version without its resource version. Expected: configmap/ocloud-telemetry-nodes configured
```

### 6.2 Result on joule

| Check (Ravi, 2026-12-16) | Result |
|---|---|
| Backup | `~/agent-nodes-before-tb43.yaml` saved |
| Render, tag `f345716` | `AUTH_REQUIRED=false` 0 times |
| `kubectl apply` | ConfigMap configured. Namespace and DaemonSet unchanged. |
| joule pod | Deleted and made again by the DaemonSet. Rollout complete. |
| joule `/healthz` | `version` `f345716`, `auth_required` true |
| joule `/catalog` | 401 without the token, 200 with it |
| ETHOS `/telemetry/catalog` for `ocudu-mono_swphy_pega_samsung_o5gs_joule` | `server` joule, `agent_reachable` true, `reason` null |
| kepler | Unchanged: `f345716`, `auth_required` true |
| Open | Remove the switch `AUTH_REQUIRED` from the code after one week (TD72) |

## 7. Troubleshooting

| Symptom | Cause and action |
|---|---|
| The pod restarts again and again. Its log shows `[Errno 98] Address already in use`. | The old agent still holds port 5010. Stop it on joule (section 2, step 4), then delete the pod with the command below. The DaemonSet makes a new one. |
| `failed to fetch oauth token: 401 UNAUTHORIZED` when the node pulls the image | The password in `regcred` is wrong or out of date. Delete this secret in `ocloud-telemetry` only, and make it again as in section 2, step 3. Then delete the pod. |
| Port 5011 or 5010 does not answer from the KVM | A firewall of the platform can be the cause (assumed). Run the same `curl` on joule with `localhost`. |
| `no answer from ptp4l` in `/health` | The PTP offset is unknown. If `ptp4l` started again, start the pod again: see section 8. |

**KVM**

```bash
kubectl -n ocloud-telemetry delete pod -l app=ocloud-telemetry-agent
# pod "ocloud-telemetry-agent-ID" deleted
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
