# PDU collector API, version 1

**Purpose:** the REST routes of the PDU collector on galileo, and the way it reads the lab PDU.
**Status:** 2026-12-23. Running on galileo since 2026-12-16 (Ravi), version `99c8806` and poll 1 s since 2026-12-20. The poll timestamps in `/metrics` (section 3) are live since 2026-12-18. The install steps are in [pdu-collector.md](../3-operations/pdu-collector.md).

The PDU (power distribution unit) is a Raritan PX4-5256CR, firmware 4.3.11. It meters each outlet. The collector reads the testbed outlets. It gives the server power and the RU (radio unit) power for a time window, in the shape of the agent `/window` (TD75). A TD number is a decision in [design.md](../1-overview/design.md).

## 1. Routes

| Route | Token | Answer |
|---|---|---|
| `GET /healthz` | No | `ok`, `ts` (collector clock), `version`, `poll_s` (in use, with back-off), `newest_sample_age_s` |
| `GET /window?from=<unix s>&to=<unix s>` | Yes | Server and RU power between two times: section 2 |
| `GET /metrics` | Yes | Prometheus text format: section 3 |

The token is the bearer token of the agent (TD57). The file is `/etc/ocloud-pdu/token`, mode 600. A request without a valid token gets 401. The collector never logs or returns the token or the PDU credentials.

## 2. Window answer

```json
{
  "contract_version": 1,
  "source": "pdu",
  "from": 1765860000.0,
  "to": 1765860060.0,
  "duration_s": 60.0,
  "servers": [
    {"server": "kepler", "outlets": [6], "source": "pdu", "mean_w": 238.1,
     "energy_j": 14286.0, "coverage": 1.0, "samples": 13, "reason": null},
    {"server": "joule", "outlets": [3, 12], "source": "pdu", "mean_w": null,
     "energy_j": null, "coverage": null, "samples": null,
     "reason": "server power not metered yet"}
  ],
  "rus": [
    {"ru": "RU-A", "outlets": [1], "source": "pdu", "mean_w": 33.0, "energy_j": 1980.0,
     "coverage": 1.0, "samples": 13, "reason": null},
    {"ru": "RU-B", "outlets": [2], "source": "pdu", "mean_w": 29.0, "energy_j": 1740.0,
     "coverage": 1.0, "samples": 13, "reason": null}
  ],
  "quality": []
}
```

The example values are the idle readings of Ravi on 2026-12-16, as an illustration.

| Field | Meaning |
|---|---|
| `mean_w` | Sum over the outlets of (energy of the outlet / covered time of the outlet) |
| `energy_j` | Sum of the outlet energies in the covered part of the window |
| `coverage` | The lowest outlet coverage: covered time / window length |
| `samples` | The lowest number of outlet samples in the window |
| `reason` | `null` when the values are present. Otherwise the reason, and `mean_w` and `energy_j` are `null`. |

| Reason | Cause |
|---|---|
| `server power not metered yet` | The server has `state = not_connected` in the outlet map. joule has it until its active power supply is on outlet 3 (TD68). |
| `server power implausible` | The server mean is below `floor_w` (50 W). A cord is out, or the server is off. |
| `no PDU samples in the window` | An outlet of the group has no covered time in the window |

A missing value is `null` with a reason, never 0. The site power (server plus RU) is not in this answer. ETHOS adds the RU only when the run's server held that RU (tracker E12).

| Quality flag | Meaning |
|---|---|
| `low_coverage` | A group has `coverage` below 0.95. The values stay, as in the agent. |
| `short_window` | The window is shorter than 10 polls: 10 s at the poll of 1 s |
| `clock_step` | The clock of galileo changed inside the window |

| Error | Cause |
|---|---|
| 401 | No token, or a wrong token |
| 410 | `from` is older than the memory of the collector: 6 h, about 21,610 entries for each outlet at the poll of 1 s |
| 422 | `from` or `to` is not a Unix time, `to` is not after `from`, or `to` is in the future |

ETHOS measures the window with its own clock. It reads `ts` of `/healthz` and applies the clock offset as for the agent ([telemetry-contract.md](telemetry-contract.md), section 6.5). galileo uses NTP (offset 0.1 ms, Ravi, 2026-12-16).

## 3. Metrics

Every name starts with `ocloud_telemetry_pdu_`. Energy is a counter in joules; Prometheus derives the power with `rate()`. The labels `server` and `ru` come from the outlet map. The one that does not apply is empty.

| Metric | Type | Labels |
|---|---|---|
| `outlet_energy_joules_total` | counter | `outlet`, `server`, `ru` |
| `outlet_power_watts` | gauge | `outlet`, `server`, `ru` |
| `outlet_last_sample_timestamp_seconds` | gauge | `outlet`, `server`, `ru` |
| `outlet_meter_energy_ratio` | gauge | `outlet`, `server`, `ru` |
| `server_connected` | gauge | `server` |
| `poll_errors_total` | counter | none |
| `info` | gauge | `version` |

```
ocloud_telemetry_pdu_outlet_energy_joules_total{outlet="6",server="kepler",ru=""} 856800.0 1766040000397
ocloud_telemetry_pdu_outlet_power_watts{outlet="2",server="",ru="RU-B"} 29.0 1766040000397
ocloud_telemetry_pdu_server_connected{server="joule"} 0 1766040000397
```

`outlet_energy_joules_total`, `outlet_power_watts` and `server_connected` carry an explicit timestamp in milliseconds. It is the poll time of the reading on the collector clock, the same time as in `/window`. For `server_connected` it is the newest poll time of the server outlets. Two scrapes of the same reading give the same timestamp, so Prometheus stores the reading once, at its poll time. The timestamp is never later than the scrape (`pdu_collector/api.py`, `_poll_ms`). The other series have no timestamp, and Prometheus stores them at the scrape time.

The energy counter holds the last power until the next reading, also over a failed poll. So a gap in the samples never means less energy. The reader decides which gap is too long. `/window` does not cover a gap after a failed poll. The counter adds the energy of that gap since version `99c8806` (TB63).

`outlet_meter_energy_ratio` is the integrated energy divided by the PDU Wh counter, over spans without a gap. It checks the integration (target 0.99 to 1.01 after one day), not the accuracy of the PDU meter.

## 4. Read path to the PDU

| Item | Value |
|---|---|
| Protocol | JSON-RPC 2.0 over HTTPS, port 443 |
| TLS | Certificate pinning (TD80). The SHA-256 fingerprint of the PDU certificate is `pin_sha256` in the outlet map. On each connect the collector compares it before it sends anything, and refuses another certificate with one log line. There is no setting that turns the check off. |
| Account | A view-only role ("Unrestricted View Privileges"), made by Ravi |
| Session | One `newSession` at the start. The token is reused, and a new session is made only after a 401. |
| Start | `getOutlets`, then `getMetaData` and `getSensors` for each configured outlet. A label that is not the outlet number stops the start. |
| Power read | One `performBulk` on `/bulk` per poll, with one `getReading` for the `activePower` sensor of each outlet |
| Quality read | Every 60 s, one more bulk of `getReading` for voltage, current, power factor and active energy |
| Allowlist | Only `newSession` on `/session`, `performBulk` on `/bulk` with `getReading` inside, and `getOutlets`, `getMetaData`, `getSensors`, `getReading` elsewhere. Any other call raises before a request is sent (`pdu_collector/client.py`, `check_call`). |
| Outlets | Only the outlets of the map, all inside `allowed_outlets` = 1, 2, 3, 6, 12. Any other outlet stops the start. |
| Poll | 1 s since 2026-12-20, 5 s before (TD69). The code refuses less than 1 s. After 3 errors in a row: 5 s; after 6: 30 s. |
| Time | The collector clock of galileo. The PDU clock is wrong (year 2000), so its timestamp only marks a repeated reading, which adds no sample. |

The PDU measures its sensors every second. The PX4 datasheet gives an accuracy of ±0.5 % (IEC 62053-21). No test in this lab has checked it. The collector integrates the power samples. It does not use the Wh counter for a window, because 1 Wh is about 15 s of kepler at idle. The resolution of 1 Wh is assumed: `outletSensorResolution` on the PDU settles it.

## 5. References

- Raritan PX4 user guide 4.3.11: https://cdn1.raritan.com/download/pdu-g4/4.3.11/PDU_G4_UG_H1_4.3.11.pdf
- Raritan JSON-RPC 4.3.11: https://help.raritan.com/json-rpc/4.3.11/ (bulk requests, sessions, `NumericSensor.Reading`)
- PX4 datasheet (accuracy): https://www.raritan.com/assets/ram/resources/data_sheets/RAR_PX4_Datasheet_Final.pdf
- Code: `pdu_collector/client.py`, `pdu_collector/collector.py`, `pdu_collector/api.py`, `agent/window.py`, `agent/store.py`, `agent/api/auth.py`.
- Tests: `tests/test_pdu_collector.py`.
