# Agent as a host service on joule

**Purpose:** read the state of the agent service on joule, and prepare an update of it.
**Status:** in use. Ravi read the live state on 2026-12-14 (verified). The update steps in section 4 are planned and were not run. Each block holds one command. The lines after the command show the expected output.

ETHOS uses this service: see its decision D10 in `DESIGN_DECISIONS.md:160-168` (repository `ravi-ethos-rApp-doc`). Addresses and paths are in [lab-parameters.md](lab-parameters.md).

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
| Unit file content, code folder, installed code version | unknown (open check). The unit file is not in this repository. | - |
| Run folder | `/mnt/debugging-logs/runs`, the default of the code. The setting of the unit is unknown. | `agent/config.py:22` |
| Start after a reboot | unknown (open check) | - |

perf and uncore are on, so every capture has the gap of TB1. ETHOS refuses an OAI capture in this state (TB40).

The service runs on the host. It is not a pod, and the DaemonSet is not deployed: see [deploy-daemonset.md](deploy-daemonset.md).

## 2. Service state

Run these commands on joule.

```bash
systemctl status ocloud-telemetry-agent --no-pager
# ocloud-telemetry-agent.service - O-Cloud Telemetry Agent (serve mode, REST on 5010)
#      Active: active (running) since <date>
```

Read the code folder and the start setting. This command does not print the environment of the unit:

```bash
systemctl show ocloud-telemetry-agent -p FragmentPath -p WorkingDirectory -p UnitFileState
# FragmentPath=<unit file>
# WorkingDirectory=<code folder>
# UnitFileState=<enabled or disabled>
```

```bash
journalctl -u ocloud-telemetry-agent -n 20 --no-pager
# ... collectors active: <names>
# ... serving on 0.0.0.0:5010
```

## 3. Agent state over REST

Run these commands on joule, or on the ETHOS host with the address of joule in place of `localhost`.

```bash
curl -s -m 5 localhost:5010/healthz
# {"ok":true,"ts":<time>}
```

```bash
curl -s -m 5 localhost:5010/experiment/status
# {"active":false,"collectors":[...],"skipped":{...},...}
```

The fields are in [agent-rest-api.md](../2-interfaces/agent-rest-api.md), section 3.

## 4. Update (planned)

**Ravi runs these steps, with Ravi's OK for each update.** An update changes the host. R1b prepares the exact commands after the open checks of section 1 are answered.

1. Check that no run is active: `active` must be `false`.
2. Record the installed code version and keep a copy of the code folder.
3. Put the new code version into the code folder.
4. Restart the service:

   ```bash
   sudo systemctl restart ocloud-telemetry-agent
   # (no output on success)
   ```

5. Repeat the checks of sections 2 and 3.
6. If a check fails, put the old code folder back and restart the service again.

A restart ends the active run and clears the data in memory. Do not restart during a test run.

## 5. References

- `agent/main.py`, `agent/config.py`, `agent/api/rest.py`.
- Decisions TD4, TD49 and TD55 in [design.md](../1-overview/design.md). Bugs: [tracker.md](../tracker.md).
