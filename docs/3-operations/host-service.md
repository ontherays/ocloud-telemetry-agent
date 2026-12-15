# Agent as a host service on joule

**Purpose:** read the state of the old agent service on joule, and keep it as the rollback.
**Status:** disabled since 2026-12-14 and kept as the rollback. The DaemonSet replaced it (TD58). Section 1 holds the state that Ravi read on 2026-12-14, before the change. Each block names its host. Every command has its expected output in a comment.

ETHOS used this service, and now uses the DaemonSet at the same address: see its decision D10 in `DESIGN_DECISIONS.md:160-168` (repository `ravi-ethos-rApp-doc`).

## 0. Variables

Run this block first, in every new shell on the KVM. The values come from [lab-parameters.md](lab-parameters.md).

**KVM**

```bash
GALILEO=192.168.8.35; JOULE=192.168.206.82; KEPLER=192.168.206.238   # lab addresses. Expected: no output
```

## 1. Service facts

| Item | Value | Source |
|---|---|---|
| Node | joule | Ravi, 2026-12-14 |
| systemd unit | `ocloud-telemetry-agent.service` | Ravi, 2026-12-14 |
| Description | O-Cloud Telemetry Agent (serve mode, REST on 5010) | Ravi, 2026-12-14 |
| Process | `python3 -m agent.main serve` | Ravi, 2026-12-14 |
| Listening address | All interfaces, port 5010 | Ravi, 2026-12-14 |
| Reachable from the ETHOS host (KVM) | Yes: `/healthz` answers `{"ok":true}` | Ravi, 2026-12-14 |
| Active collectors | cpuidle, procstat, rapl, cpufreq, numa, perf, uncore | Ravi, 2026-12-14 |
| Skipped collectors | threads: no gNB process ran when the agent started (TB2) | Ravi, 2026-12-14 |
| Health verdict | `false`. The cause is unknown (open check). | Ravi, 2026-12-14 |
| Newest run folders | 2026-08-27, label `A-ocudu-no-gnb` | Ravi, 2026-12-14 |
| Unit file | `/etc/systemd/system/ocloud-telemetry-agent.service`. It is not in this repository. | Ravi, 2026-12-14 |
| User, restart rule | root, `Restart=on-failure` | Ravi, 2026-12-14 |
| Code folder | `/var/home/sysadmin/ocloud-telemetry-agent`, without git | Ravi, 2026-12-14 |
| Python | 3.9.2 | Ravi, 2026-12-14 |
| Running since | 2026-11-11 06:23:10 UTC | Ravi, 2026-12-14 |
| Code version | Commit `05da550`, with one difference in `agent/`: the default of `GNB_CONFIG_PATH` in `agent/config.py`. The unit sets this value, so the difference has no effect. | Comparison of the saved copy with git, 2026-12-14 |
| Settings | `NODE_NAME=joule`, `GNB_COMM=gnb,nr-softmodem`, `API_HOST=0.0.0.0`, `API_PORT=5010`, `WATCH_PCI=0000:ca:01.3`. perf, uncore, numa, cpufreq and health are on. | Ravi, 2026-12-14 |
| Run folder and gNB configuration | `/mnt/debugging-logs/runs` and `/mnt/debugging-logs/gnb-config.yml` | Ravi, 2026-12-14 |
| Start after a reboot | No: the unit is disabled | Ravi, 2026-12-14 |

After a rollback, perf and uncore are on, so every capture has the gap of TB1. ETHOS refuses an OAI capture in this state (TB40).

The service runs on the host. It is not a pod.

## 2. Service state

**joule**

```bash
systemctl status ocloud-telemetry-agent --no-pager | head -3   # Expected: ... Active: inactive (dead). Active only after a rollback.
systemctl show ocloud-telemetry-agent -p FragmentPath -p WorkingDirectory -p UnitFileState   # no environment of the unit. Expected: FragmentPath=/etc/systemd/system/ocloud-telemetry-agent.service, WorkingDirectory=/var/home/sysadmin/ocloud-telemetry-agent, UnitFileState=disabled
journalctl -u ocloud-telemetry-agent -n 20 --no-pager   # Expected: ... collectors active: NAMES and ... serving on 0.0.0.0:5010
```

## 3. Agent state over REST

**KVM**

```bash
curl -s -m 5 http://$JOULE:5010/healthz   # Expected, old agent: {"ok":true,"ts":UNIX_S}
curl -s -m 5 http://$JOULE:5010/experiment/status   # Expected: {"active":false,"collectors":[...],"skipped":{...},...}
```

This agent has no version in `/healthz`, no `/catalog` and no `/window`. Port 5010 now belongs to the new agent: see [agent-rest-api.md](../2-interfaces/agent-rest-api.md). The commands above show the old agent only after a rollback.

## 4. Replacement and rollback

The steps are in [deploy-daemonset.md](deploy-daemonset.md), sections 2 and 3. Rules for the old agent:

- Do not change the unit file or the code folder. Ravi removes them after the open check in [tracker.md](../tracker.md), section 3.
- The rollback starts the unit again after the pod has left joule.

| Rollback copy | Place |
|---|---|
| First | The code folder on joule |
| Second | On the KVM: archive `~/joule-agent-copy-2026-12-14.tgz`, unpacked in `~/joule-agent-copy-2026-12-14/`. It is identical to the code on joule: the fingerprint of `agent/*.py` is equal (2026-12-14). Read only. Never commit it. |

## 5. References

- Code of this agent: commit `05da550`.
- Decisions TD4, TD49 and TD58 in [design.md](../1-overview/design.md). Bugs: [tracker.md](../tracker.md). New agent: [agent-module-design.md](../1-overview/agent-module-design.md).
