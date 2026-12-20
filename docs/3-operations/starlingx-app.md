# Agent as a StarlingX application

**Purpose:** move the agent on joule and kepler from the DaemonSet made with `kubectl` to the StarlingX application `ocloud-telemetry`.
**Status:** applied on controller-1 since 2026-12-17 10:56 UTC, image `2f030d1`, package built from `main` `1b9f3c2` (verified, section 7). An earlier apply stalled and was aborted (section 2, results). Ravi runs every step. Each block names its host. Every command has its expected output in a comment.

The application holds the Helm chart `charts/ocloud-telemetry-agent` and the FluxCD manifests of `stx-app/` (TD82, TD83). The chart makes the same DaemonSet and ConfigMap as `deploy/base` (section 1). The token Secret stays outside the application.

## 0. Variables

Run this block first, in every new shell, on the KVM and on the controller. The values come from [lab-parameters.md](lab-parameters.md).

**KVM and active controller**

```bash
GALILEO=192.168.8.35; JOULE=192.168.206.82; KEPLER=192.168.206.238; CONTROLLER=10.10.10.2; APP_TAR=ocloud-telemetry-24.09-1.tgz   # lab addresses and the file name. Expected: no output
```

The KVM has no route to the controller. It reaches it through galileo: `ssh -J root@"$GALILEO" sysadmin@"$CONTROLLER"`. On the controller, run `source /etc/platform/openrc` before a `system` command.

## 1. Content

| Item | Value |
|---|---|
| Application | `ocloud-telemetry`, version `24.09-1`, FluxCD format of StarlingX 24.09 (`stx-app/metadata.yaml`) |
| Chart | `ocloud-telemetry-agent` 0.1.0: Namespace (off in the application), ConfigMap `ocloud-telemetry-nodes`, DaemonSet `ocloud-telemetry-agent` |
| Lab values | `ocloud-telemetry-agent-static-overrides.yaml`: image tag `2f030d1`, the settings of joule and kepler. A test keeps them equal to `deploy/base/nodes.yaml`. |
| Pull secrets | `default-registry-key` (made by StarlingX for its local registry), then `regcred` in the namespace (TD70). `deploy/base` keeps `regcred` only. |
| Image repository | `ravi/ocloud-telemetry-agent` on the lab registry is public, because the apply pulls the image on the controller without a pull secret (TD84). A new tag pushed to the same repository is also public. |
| Token | Secret `ocloud-telemetry-token`, made by hand (`existingSecret`). Not in the chart and not in the tarball. |
| Namespace | `ocloud-telemetry`. It exists already, with the token Secret. The application does not make it and does not own it. |
| Python plugin | None. The system overrides are empty. |
| Chart repository | `helm_repo: stx-platform` in `stx-app/metadata.yaml`. StarlingX publishes the chart there on upload. The HelmRepository of Flux reads the same repository (TD85). |

Render check on the KVM, 2026-12-17: `helm template` with the lab values against the kustomize build of `deploy/base`. The Namespace is equal. The DaemonSet is equal except the pull secret list. The ConfigMap holds the same settings for each node; only the order of the lines and the comments differ. `tests/test_manifests.py` repeats this check.

## 2. Checks before the move

**Active controller**

```bash
system application-list | grep -E 'ocloud-telemetry|platform-integ-apps'   # Expected: platform-integ-apps applied, no ocloud-telemetry line
system kube-version-list | grep active   # Expected: one active version, 1.24.4 or later
sudo grep -rh -E '^apiVersion|url:' /opt/platform/fluxcd --include=helmrepository.yaml | sort -u   # Flux API of the installed apps. Expected: source.toolkit.fluxcd.io/v1 and http://192.168.206.1:8080/helm_charts/stx-platform
system host-show $(hostname) | grep -A3 capabilities | grep -o "Controller-[A-Za-z]*"   # this controller is the active one. Expected: Controller-Active
```

The third line checks two assumptions taken from the StarlingX `r/stx.10.0` sources: the Flux API version and the address of the chart repository (`stx-app/fluxcd-manifests/base/helmrepository.yaml`). If a value differs, stop and report it.

Check that the controller can pull the image without a login. Use `curl`, not `python3`: `curl` uses the system CA store. The token stays in the variable `T` and is not printed.

**Active controller**

```bash
T=$(curl -s -m 10 "https://bmw.ece.ntust.edu.tw/v2/auth?service=bmw.ece.ntust.edu.tw&scope=repository:ravi/ocloud-telemetry-agent:pull" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("token") or d.get("access_token"))')   # anonymous pull token. Expected: no output
curl -s -m 10 -o /dev/null -w '%{http_code}\n' -I -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json' https://bmw.ece.ntust.edu.tw/v2/ravi/ocloud-telemetry-agent/manifests/2f030d1   # Expected: 200
```

Results, 2026-12-17 (Ravi):

- controller-1 is the active controller. Kubernetes v1.29.2.
- Flux APIs: `source.toolkit.fluxcd.io/v1` and `helm.toolkit.fluxcd.io/v2`. The chart repository URL `http://192.168.206.1:8080/helm_charts/stx-platform` is the one in `stx-app/fluxcd-manifests/base/helmrepository.yaml`.
- No `ocloud-telemetry` application and no HelmRelease exist. `platform-integ-apps` is applied.
- The running DaemonSet uses `bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:2f030d1`.
- The repository `ravi/ocloud-telemetry-agent` is public since 2026-12-17. The anonymous pull of `2f030d1` gives 200 from the KVM and from controller-1.
- On controller-1, `python3` alone fails the HTTPS check to the registry ("unable to get local issuer certificate"). It works with `SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt`. `curl` works.
- The Secret `default-registry-key` does not exist in the namespace `ocloud-telemetry` before the apply.
- An application apply pulls the chart images on the controller without the namespace pull secret, and pushes them to `registry.local:9001`. The pods of `oran-o2` run from `registry.local:9001/docker.io/...` with the Secret `default-registry-key`.
- The first upload failed at `helm lint`, because the chart default image tag was empty. Branch `starlingx-app-chart-lint` fixes this. The agents kept running, because nothing was removed before the upload.
- The second upload passed (`uploaded | completed` at 10:28:21 UTC), and the image download of the apply passed. The kubectl objects were removed at about 10:29 UTC.
- The apply then stayed at "Applying app ocloud-telemetry", and no DaemonSet or pod was made. The Flux HelmChart `ocloud-telemetry-ocloud-telemetry-agent` showed `Stalled=True` with "no chart name found". Flux does not retry a stalled chart.
- Cause: StarlingX published the chart to `helm_charts/starlingx`, not to `helm_charts/stx-platform`, which the HelmRepository reads. `stx-app/metadata.yaml` had no `helm_repo` key. Branch `starlingx-app-helm-repo` adds it.
- Every installed application on controller-1 that uses `stx-platform` sets `helm_repo: stx-platform`. Without the key, StarlingX uses the `starlingx` repository.
- `system application-abort ocloud-telemetry` gave `apply-failed` at about 10:38 UTC. The rollback of section 8.2 brought both agents back at 10:39:52 UTC with image `2f030d1`. The agent gap was about 11 minutes.

## 3. Build and copy

**KVM**

```bash
# run from: ~/ocloud-telemetry-agent, on main after the merge
git status --short   # Expected: no output
tools/build_stx_app.sh ~   # Expected: /home/oai-gnb/ocloud-telemetry-24.09-1.tgz, then 11 file lines and 4 folder lines, then "image scan: bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:2f030d1: passed" and "helm lint with the chart default values: passed" and "helm_repo stx-platform matches the HelmRepository URL: passed" and "no Secret and no token in the tarball: passed"
scp -J root@"$GALILEO" ~/"$APP_TAR" sysadmin@"$CONTROLLER":   # Expected: ocloud-telemetry-24.09-1.tgz  100% ...
```

StarlingX lints the chart on upload with the chart default values only, without the overrides. StarlingX uses helm v3.14.4; the KVM has helm v4.0.4. The build script runs the same lint. It also checks that `helm_repo` names the repository of the HelmRepository URL. The image scan reads the chart values merged with the static overrides, as StarlingX does, and needs a tag for each image. It writes no tarball when a check fails.

## 4. Upload

The upload comes before section 5, because it does not touch the running pods. A failed upload thus needs no rollback, and the agents stop only for the apply.

**Active controller**

```bash
system application-upload ~/"$APP_TAR"   # Expected: a table with status uploading
for i in $(seq 1 24); do s=$(system application-list | awk -F'|' '/ ocloud-telemetry /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *uploaded*|*failed*) break;; esac; sleep 5; done   # Expected last line: ... uploaded | completed
curl -s -m 10 http://192.168.206.1:8080/helm_charts/stx-platform/index.yaml | grep -c 'name: ocloud-telemetry-agent'   # the chart is in the repository that Flux reads. Expected: 1
```

The last line is a gate. If it gives 0, stop and do not go to section 5. The agents are still running. Remove the upload record with section 8.3 and report.

After a failed upload, `system application-delete ocloud-telemetry` removes the failed upload record. Nothing runs from it. Then fix the cause and upload again (section 8.3).

## 5. Save the state and remove the kubectl objects

This step stops the agent on joule and kepler. It ends an active run and clears the 6 h of energy data in memory of both nodes. ETHOS cannot capture until section 7 ends. Do it only when no job runs.

**KVM**

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # ETHOS job lock. Expected: {"held": false, ...}. If true, wait until the job ends.
for h in $JOULE $KEPLER; do curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$h:5010/experiment/status | head -c 40; echo; done   # Expected: {"active": false, ... twice
kubectl -n ocloud-telemetry get ds/ocloud-telemetry-agent cm/ocloud-telemetry-nodes -o yaml > ~/agent-before-stx-app.yaml && grep -c '^  kind:' ~/agent-before-stx-app.yaml   # Expected: 2
kubectl -n ocloud-telemetry get secret ocloud-telemetry-token regcred -o name   # the two Secrets stay. Expected: secret/ocloud-telemetry-token and secret/regcred
kubectl -n ocloud-telemetry delete ds/ocloud-telemetry-agent cm/ocloud-telemetry-nodes   # Expected: daemonset.apps "ocloud-telemetry-agent" deleted, configmap "ocloud-telemetry-nodes" deleted
```

Helm does not take over an object that it did not make. The install of section 6 then fails on the old DaemonSet and ConfigMap, so both go before it. The Namespace and the two Secrets stay.

## 6. Apply

**Active controller**

```bash
system application-apply ocloud-telemetry   # Expected: a table with status applying
sudo tail -n 200 -f /var/log/sysinv.log | grep -i ocloud   # read-only. Expected: lines about the image download and the apply. Press Ctrl-C to stop.
for i in $(seq 1 60); do s=$(system application-list | awk -F'|' '/ ocloud-telemetry /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; sleep 5; done   # Expected last line: ... applied | completed
```

If the progress stays at "Applying app ocloud-telemetry" for more than 3 minutes, check the chart lookup of Flux:

**KVM**

```bash
kubectl -n ocloud-telemetry get helmchart ocloud-telemetry-ocloud-telemetry-agent -o jsonpath='{range .status.conditions[*]}{.type}={.status} {.reason}: {.message}{"\n"}{end}'   # Expected: Ready=True. Stalled=True means Flux will not retry.
```

If it shows `Stalled=True`, abort the apply and go to section 8.2:

**Active controller**

```bash
system application-abort ocloud-telemetry   # Expected: status apply-failed, "operation aborted by user"
```

## 7. Checks

**KVM**

```bash
kubectl -n ocloud-telemetry get pods -o wide -l app=ocloud-telemetry-agent   # Expected: two pods Running, one on joule and one on kepler
kubectl -n ocloud-telemetry get pods -l app=ocloud-telemetry-agent -o jsonpath='{range .items[*]}{.spec.nodeName}{" "}{.spec.containers[0].image}{"\n"}{end}'   # Expected: joule and kepler, each with registry.local:9001/bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:2f030d1
kubectl -n ocloud-telemetry get secret default-registry-key -o name   # Expected: secret/default-registry-key
for h in $JOULE $KEPLER; do curl -s -m 5 http://$h:5010/healthz; echo; done   # Expected: "ok": true, "version": "2f030d1", "auth_required": true, twice
for h in $JOULE $KEPLER; do curl -s -m 5 -o /dev/null -w '%{http_code} ' http://$h:5010/catalog; curl -s -m 5 -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$h:5010/catalog; done   # Expected: 401 200, twice
for c in ocudu-mono_swphy_pega_samsung_o5gs_joule ocudu-mono_swphy_pega_samsung_o5gs_kepler; do curl -s -m 20 "http://127.0.0.1:8081/telemetry/catalog?config_id=$c" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["server"], d["agent_reachable"], d.get("reason"))'; done   # Expected: joule True None, kepler True None
```

The pods run the image from the StarlingX local registry `registry.local:9001`, not from the lab registry (result of 2026-12-17).

If the pods show `ImagePullBackOff` and the Secret `default-registry-key` is missing, stop. Do not make the Secret by hand. Go to section 8 and report.

Then run the `/metrics` check of [deploy-daemonset.md](deploy-daemonset.md), section 5.2, for joule and for kepler. Expected: ratio 1.0000 and coverage 1.0 on both nodes.

Results, 2026-12-17 (Ravi, UTC):

- Redo of section 8.3: `application-remove` gave `uploaded | completed` at 10:53:53. `application-delete` gave "Application ocloud-telemetry deleted." After the remove, the kubectl DaemonSet was still 2/2, the token Secret was present and no HelmRelease was left.
- Package built from `1b9f3c2`: the same sha256 `9d6f0593717f67f362da161269dc94984c2aba8fcc3ac361c157b5bdb1edcbf1` on the KVM and on controller-1. Both build checks passed.
- Upload at 10:55:16, `uploaded | completed` at 10:55:19. Index gate: `stx-platform` 1. The `starlingx` repository also gives 1: the unused copy of the first upload.
- The kubectl DaemonSet and ConfigMap were saved to `~/agent-before-stx-app.yaml` (2 objects, image `2f030d1`) and removed at about 10:55.
- Apply at 10:55:18, "retrieving docker" at 10:56:01, `applied | completed` at 10:56:18. The agent gap was about 2 minutes.
- Pods: 2 Running, 0 restarts, one on joule and one on kepler. Image `registry.local:9001/bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent:2f030d1`. `system registry-image-tags bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent` lists `2f030d1`.
- Pull secrets of the pods: `default-registry-key`, then `regcred`.
- The DaemonSet is managed by Helm (release `ocloud-telemetry-agent`), 2/2. The HelmRelease is READY True: "Helm install succeeded for release ocloud-telemetry/ocloud-telemetry-agent.v1 with chart ocloud-telemetry-agent@0.1.0".
- `/healthz`: version `2f030d1`, `auth_required` true on both nodes. `/catalog`: 401 without the token, 200 with it, on both nodes.
- ETHOS `/telemetry/catalog`: joule True None, kepler True None.
- `/metrics` check over 60 s: joule 7842.76 J on both sides, kepler 7657.11 J on both sides. Ratio 1.0000 and coverage 1.0 on both nodes (recorded in the session report; raw output not kept).

A new image tag later goes through a user override, which the application keeps across an update (`maintain_user_overrides`). First push the new image to the same public repository `ravi/ocloud-telemetry-agent`. Then run the pull check of section 2 with the new tag in place of `2f030d1`. Expected: 200. The apply copies the new tag from the public lab repository into `registry.local:9001`, and the pods then run from there.

**Active controller**

```bash
system helm-override-update ocloud-telemetry ocloud-telemetry-agent ocloud-telemetry --set image.tag="${TAG:?set TAG to the short commit of the new image}"   # Expected: a table with user_overrides image: tag: ...
system application-apply ocloud-telemetry   # Expected: applying, then applied in application-list
system registry-image-tags bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent   # Expected: the list holds the new tag
```

### 7.1 Update to the image with the CU and DU roles

The new image needs no new setting and no new package. Only the image tag changes. This step changes the O-Cloud. Ravi approves it first.

The restart of the agents ends an active run. It also clears the 6 h of energy data in memory. Do it only when `GET /lock` of ETHOS shows `"held": false` and no job runs on kepler or joule.

**KVM**

```bash
# run from: ~/ocloud-telemetry-agent
GALILEO=192.168.8.35; JOULE=192.168.206.82; KEPLER=192.168.206.238   # lab addresses. Expected: no output
REPO=bmw.ece.ntust.edu.tw/ravi/ocloud-telemetry-agent   # Expected: no output
TAG=$(docker images "$REPO" --format '{{.CreatedAt}} {{.Tag}}' | sort | tail -1 | awk '{print $NF}'); echo "$TAG"   # the newest local image. Expected: the tag of the report
docker run --rm --entrypoint cat "$REPO:$TAG" agent/VERSION   # Expected: the same tag
docker push "$REPO:$TAG"   # the repository is public. Expected: ... digest: sha256:...
curl -s -m 5 http://127.0.0.1:8081/lock   # Expected: {"held": false, ...}. If true, stop here.
for h in $JOULE $KEPLER; do curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$h:5010/experiment/status | head -c 40; echo; done   # Expected: {"active": false, ... twice
```

Then run the pull check of section 2 with the new tag on the active controller. Expected: 200.

**Active controller**

```bash
source /etc/platform/openrc   # Expected: no output
read -r -p 'TAG: ' TAG   # type the tag of the KVM block. Expected: no output
system helm-override-update ocloud-telemetry ocloud-telemetry-agent ocloud-telemetry --reuse-values --set image.tag="${TAG:?}"   # Expected: a table with user_overrides image: tag: ...
system application-apply ocloud-telemetry   # Expected: a table with status applying
for i in $(seq 1 60); do s=$(system application-list | awk -F'|' '/ ocloud-telemetry /{print $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; sleep 5; done   # Expected last line: ... applied | completed
```

**KVM**

```bash
for h in $JOULE $KEPLER; do curl -s -m 5 http://$h:5010/healthz; echo; done   # Expected: "ok": true and the new tag as "version", twice
for h in $JOULE $KEPLER; do curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$h:5010/metrics | grep -c 'role="cu"\|role="du"'; done   # Prometheus has no new role. Expected: 0, twice
```

Check the roles in the next run with a split gNB. `roles.csv` must hold `cu` and `du`, and the header of `cores.csv` must end with `idle_POLL_s,idle_C1_s`.

Rollback: run the controller block again with `2f030d1` as the tag. The `/healthz` line must then show `2f030d1`.

## 8. Rollback to the kubectl DaemonSet

The file `~/agent-before-stx-app.yaml` of section 5 holds the image `2f030d1`.

The application pods do not use `regcred`: they pull from `registry.local:9001` with `default-registry-key`. `regcred` stays in the namespace for the kubectl rollback of section 8.2.

### 8.1 The application is applied

**Active controller**

```bash
system application-remove ocloud-telemetry   # Expected: removing, then uploaded in application-list
```

**KVM**

```bash
kubectl -n ocloud-telemetry get secret ocloud-telemetry-token -o name   # Expected: secret/ocloud-telemetry-token. If missing, make it again: deploy-daemonset.md, section 2, step 1.
grep -v -E '^    (resourceVersion|uid|creationTimestamp):' ~/agent-before-stx-app.yaml | kubectl apply -f -   # Expected: daemonset.apps/ocloud-telemetry-agent created, configmap/ocloud-telemetry-nodes created
kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s   # Expected: successfully rolled out
```

Then repeat the `/healthz` line of section 7. `system application-delete ocloud-telemetry` removes the uploaded application; run it only if Ravi decides to drop it.

### 8.2 The apply is stuck or failed

If `system application-list` still shows `applying`, run `system application-abort ocloud-telemetry` on the active controller first. Expected: status `apply-failed`. Do not remove the application. Then restore the agents directly:

**KVM**

```bash
kubectl -n ocloud-telemetry get secret ocloud-telemetry-token -o name   # Expected: secret/ocloud-telemetry-token
grep -v -E '^    (resourceVersion|uid|creationTimestamp):' ~/agent-before-stx-app.yaml | kubectl apply -f -   # Expected: daemonset.apps/ocloud-telemetry-agent created, configmap/ocloud-telemetry-nodes created
kubectl -n ocloud-telemetry rollout status ds/ocloud-telemetry-agent --timeout=180s   # Expected: successfully rolled out
```

The failed application record can stay. Helm does not take over a DaemonSet that it did not make, so the restored agents are safe. Then repeat the `/healthz` line of section 7.

### 8.3 Redo after a failed upload or apply

**Active controller**

```bash
system application-remove ocloud-telemetry   # skip this line for a failed upload record. Expected: status uploaded
system application-delete ocloud-telemetry   # Expected: Application ocloud-telemetry deleted.
```

Then do sections 3 to 7 again. Remove and delete do not touch the Namespace, the token Secret or a kubectl DaemonSet. None of them is a resource of the application manifests (comment in `stx-app/fluxcd-manifests/base/kustomization.yaml`).


## 9. References

- Code: `charts/ocloud-telemetry-agent/`, `stx-app/`, `tools/build_stx_app.sh`, `deploy/base/`. Tests: `tests/test_manifests.py`.
- [design.md](../1-overview/design.md) TD67, TD70, TD82 to TD85. [deploy-daemonset.md](deploy-daemonset.md) for the kubectl path.
- StarlingX `r/stx.10.0`, metrics-server application (the format of `metadata.yaml` and of the FluxCD manifests): https://opendev.org/starlingx/metrics-server-armada-app/src/branch/r/stx.10.0/stx-metrics-server-helm/stx-metrics-server-helm
- StarlingX application commands: https://docs.starlingx.io/admintasks/kubernetes/admin-application-commands-and-helm-overrides.html
