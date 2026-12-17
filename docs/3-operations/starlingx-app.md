# Agent as a StarlingX application

**Purpose:** move the agent on joule and kepler from the DaemonSet made with `kubectl` to the StarlingX application `ocloud-telemetry`.
**Status:** 2026-12-17. Built and tested on the KVM (branch `starlingx-app-package`). Not uploaded and not applied. Ravi runs every step. Each block names its host. Every command has its expected output in a comment.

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
| Lab values | `ocloud-telemetry-agent-static-overrides.yaml`: image tag `f345716`, the settings of joule and kepler. A test keeps them equal to `deploy/base/nodes.yaml`. |
| Pull secret | `regcred` in the namespace (TD70) |
| Token | Secret `ocloud-telemetry-token`, made by hand (`existingSecret`). Not in the chart and not in the tarball. |
| Namespace | `ocloud-telemetry`. It exists already, with the token Secret. The application does not make it and does not own it. |
| Python plugin | None. The system overrides are empty. |

Render check on the KVM, 2026-12-17: `helm template` with the lab values against the kustomize build of `deploy/base`. The Namespace and the DaemonSet are equal. The ConfigMap holds the same settings for each node; only the order of the lines and the comments differ. `tests/test_manifests.py` repeats this check.

## 2. Checks before the move

**Active controller**

```bash
system application-list | grep -E 'ocloud-telemetry|platform-integ-apps'   # Expected: platform-integ-apps applied, no ocloud-telemetry line
system kube-version-list | grep active   # Expected: one active version, 1.24.4 or later
sudo grep -rh -E '^apiVersion|url:' /opt/platform/fluxcd --include=helmrepository.yaml | sort -u   # Flux API of the installed apps. Expected: source.toolkit.fluxcd.io/v1 and http://192.168.206.1:8080/helm_charts/stx-platform
```

The third line checks two assumptions taken from the StarlingX `r/stx.10.0` sources: the Flux API version and the address of the chart repository (`stx-app/fluxcd-manifests/base/helmrepository.yaml`). If a value differs, stop and report it.

## 3. Build and copy

**KVM**

```bash
# run from: ~/ocloud-telemetry-agent, on main after the merge
git status --short   # Expected: no output
tools/build_stx_app.sh ~   # Expected: /home/oai-gnb/ocloud-telemetry-24.09-1.tgz, then 11 file lines and 4 folder lines
scp -J root@"$GALILEO" ~/"$APP_TAR" sysadmin@"$CONTROLLER":   # Expected: ocloud-telemetry-24.09-1.tgz  100% ...
```

## 4. Save the state and remove the kubectl objects

This step stops the agent on joule and kepler. It ends an active run and clears the 6 h of energy data in memory of both nodes. ETHOS cannot capture until section 6 ends. Do it only when no job runs.

**KVM**

```bash
curl -s -m 5 http://127.0.0.1:8081/lock   # ETHOS job lock. Expected: {"held": false, ...}. If true, wait until the job ends.
for h in $JOULE $KEPLER; do curl -s -m 10 -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$h:5010/experiment/status | head -c 40; echo; done   # Expected: {"active": false, ... twice
kubectl -n ocloud-telemetry get ds/ocloud-telemetry-agent cm/ocloud-telemetry-nodes -o yaml > ~/agent-before-stx-app.yaml && grep -c '^  kind:' ~/agent-before-stx-app.yaml   # Expected: 2
kubectl -n ocloud-telemetry get secret ocloud-telemetry-token regcred -o name   # the two Secrets stay. Expected: secret/ocloud-telemetry-token and secret/regcred
kubectl -n ocloud-telemetry delete ds/ocloud-telemetry-agent cm/ocloud-telemetry-nodes   # Expected: daemonset.apps "ocloud-telemetry-agent" deleted, configmap "ocloud-telemetry-nodes" deleted
```

Helm does not take over an object that it did not make. The install of section 5 then fails on the old DaemonSet and ConfigMap, so both go before it. The Namespace and the two Secrets stay.

## 5. Upload and apply

**Active controller**

```bash
system application-upload ~/"$APP_TAR"   # Expected: a table with status uploading
system application-list | grep ocloud-telemetry   # repeat until done. Expected: ocloud-telemetry | 24.09-1 | ... | uploaded
system application-apply ocloud-telemetry   # Expected: a table with status applying
system application-list | grep ocloud-telemetry   # repeat until done. Expected: ... | applied | completed
```

## 6. Checks

**KVM**

```bash
kubectl -n ocloud-telemetry get pods -o wide -l app=ocloud-telemetry-agent   # Expected: two pods Running, one on joule and one on kepler
for h in $JOULE $KEPLER; do curl -s -m 5 http://$h:5010/healthz; echo; done   # Expected: "ok": true, "version": "f345716", "auth_required": true, twice
for h in $JOULE $KEPLER; do curl -s -m 5 -o /dev/null -w '%{http_code} ' http://$h:5010/catalog; curl -s -m 5 -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $(cat ~/.ocloud-agent-token)" http://$h:5010/catalog; done   # Expected: 401 200, twice
for c in ocudu-mono_swphy_pega_samsung_o5gs_joule ocudu-mono_swphy_pega_samsung_o5gs_kepler; do curl -s -m 20 "http://127.0.0.1:8081/telemetry/catalog?config_id=$c" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["server"], d["agent_reachable"], d.get("reason"))'; done   # Expected: joule True None, kepler True None
```

A new image tag later goes through a user override, which the application keeps across an update (`maintain_user_overrides`):

**Active controller**

```bash
system helm-override-update ocloud-telemetry ocloud-telemetry-agent ocloud-telemetry --set image.tag="${TAG:?set TAG to the short commit of the new image}"   # Expected: a table with user_overrides image: tag: ...
system application-apply ocloud-telemetry   # Expected: applying, then applied in application-list
```

## 7. Rollback to the kubectl DaemonSet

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

Then repeat the `/healthz` line of section 6. `system application-delete ocloud-telemetry` removes the uploaded application; run it only if Ravi decides to drop it.

## 8. References

- Code: `charts/ocloud-telemetry-agent/`, `stx-app/`, `tools/build_stx_app.sh`, `deploy/base/`. Tests: `tests/test_manifests.py`.
- [design.md](../1-overview/design.md) TD67, TD70, TD82, TD83. [deploy-daemonset.md](deploy-daemonset.md) for the kubectl path.
- StarlingX `r/stx.10.0`, metrics-server application (the format of `metadata.yaml` and of the FluxCD manifests): https://opendev.org/starlingx/metrics-server-armada-app/src/branch/r/stx.10.0/stx-metrics-server-helm/stx-metrics-server-helm
- StarlingX application commands: https://docs.starlingx.io/admintasks/kubernetes/admin-application-commands-and-helm-overrides.html
