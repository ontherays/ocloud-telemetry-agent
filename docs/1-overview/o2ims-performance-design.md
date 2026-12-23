# O2ims performance extension of pti-o2: design

**Purpose:** the design of the O2ims performance API in our `pti-o2` fork (round R3): base, API, data, report service, dictionary, deployment and tests.
**Status:** approved by Ravi on 2026-12-18, with his answers to the open questions in section 12. Built on 2026-12-18 (section 11.1), in use on StarlingX since 2026-12-18 13:27:06 UTC (section 11.2): `main` of `~/pti-o2-performance`, commits `473f272`, `95d661a` and `849662d`. The fork changes for R4 (TD91) are in use since 2026-12-19 11:43:00 UTC as `24.09-25.perf2`, and FOCOM receives the reports (sections 10.12, 11.3 and 11.4). ETHOS takes the CPU and server energy of a run from FOCOM since the same day (section 11.5). The decisions are TD10, TD88 and TD91 in [design.md](design.md).

The O2ims specification (O-RAN.WG6.TS.O2IMS-INTERFACE-R005-v13.00) is "v13" in this document. O-RAN.WG6.TS.O2-GA&P-R005-v12.00 is "GA&P". Both are licensed: this document cites clause numbers and copies no text.

## 1. Terms

| Term | Meaning |
|---|---|
| IMS | Infrastructure Management Services of the O-Cloud. Here: `pti-o2` in the StarlingX application `oran-o2`. |
| PM job | Performance measurement job: it collects measurements into the store (GA&P 3.9.5). |
| PSM | Performance Subscription Manager: the part of the IMS that builds reports from the store and sends them (GA&P 3.9.0, 3.9.9). |
| Store | Performance measurement store (GA&P 3.9.9, 3.9.11). Here: Prometheus `ocloud-prometheus`. |
| Report | One notification from the PSM to the subscriber, for one subscription and one report window. |
| Report window | The time span of the samples in one report. |
| FOCOM | The subscriber on the SMO side (repository `o2-focom-nfo`). |

## 2. Base: pti-o2 2.0.4

Read on 2026-12-18 in public clones outside the repositories of Ravi: `~/research/pti-o2` (with the tree of 2.0.4 in `~/research/pti-o2-2.0.4`) and `~/research/app-oran-o2`. V means verified at the named commit.

### 2.1 Source reference

| Item | Fact | Evidence |
|---|---|---|
| Source of the image 2.0.4 | Commit `6748085` (2024-07-01), the annotated tag `2.0.4` | V, `releases/release-2.0.4.yaml` (`ref: 6748085...`, `pti-o2imsdms` 2.0.4), `stages/container-tag.yaml` at `6748085` |
| Image on our StarlingX 10 | `docker.io/oranscinf/pti-o2imsdms:2.0.4`, a mirror of the OSC Nexus image | V, app-oran-o2 `r/stx.10.0`, `oran-o2-static-overrides.yaml:18-26`. Same digest as Nexus: assumed, `skopeo inspect` of both settles it. |
| Source of the chart | `012ba01` on the branch `j-release` (deb 2.0.4-2) | V, `helm-charts/upstream/oran-o2-helm/debian/meta_data.yaml` |
| `j-release` against the tag | `j-release` lacks `defeb29` (DMS capacity values, a `kubernetes>=30.0.0` requirement and a column type change). Its chart adds `strategy: Recreate` and a CA mount for `o2pubsub`. | V, `git log` and `git diff 6748085 012ba01` |
| Base of the fork | Tag `2.0.4` (`6748085`), because it is the code that runs. Not `j-release`. | From the rows above |

### 2.2 Build, deployment, authentication and storage

| Item | Fact at `6748085` | Evidence |
|---|---|---|
| Build | Two stages on `nexus3.onap.org:10001/onap/integration-python:12.0.0` (Alpine). A venv `/.venv` with `requirements.txt`, `requirements-stx.txt` (StarlingX clients from opendev.org) and `constraints.txt`. Code in `/src`. Runs as root. | V, `Dockerfile:1-89` |
| Processes | One Deployment `o2api` in namespace `oran-o2` with the containers `postgres`, `redis`, `o2api` (gunicorn), `watcher` and `o2pubsub`. The three app containers use the one image `o2ims.images.tags.o2service`. | V, chart `012ba01`, `templates/deployment.yaml` |
| Service | `o2api`, NodePort 30205 to port 80 | V, `templates/service.yaml` |
| Configuration | `o2app.conf` from the chart value `applicationconfig` (base64). The chart puts it in the ConfigMap `oran-o2-application-config` (`binaryData`), not in a Secret. Each app container mounts it at `/configs/o2app.conf`. | V, chart `values.yaml:52-55`, `templates/application_config.yaml:17,27`, `templates/deployment.yaml:106-108` |
| Override store | StarlingX gives the overrides to the HelmRelease from Kubernetes Secrets. app-oran-o2 does not change the chart: its build extracts `charts/` of `012ba01` as it is. | V, app-oran-o2 `r/stx.10.0`, `fluxcd-manifests/oran-o2/helmrelease.yaml:30-36`, `helm-charts/upstream/oran-o2-helm/debian/deb_folder/rules` |
| Extra volumes | The chart has no value for an extra volume or mount. A new mount needs a chart change. | V, chart `012ba01`, `templates/deployment.yaml` |
| TLS | gunicorn requires a client certificate signed by the SMO CA (`--cert-reqs 2`, `/configs/smoca.crt`): mTLS on every path | V, `charts/resources/scripts/init/o2api_start.sh:22` |
| OAuth2 | A middleware checks a bearer token on every path, `api_versions` included. `[OAUTH2]` keys: `oauth2_verify_type` (jwt or introspection), public key, algorithm, introspection endpoint, client ID and secret. | V, `o2app/entrypoints/flask_application.py:27-38`, `o2ims/views/authmiddleware.py:70-123`, `o2ims/views/authprov.py:142-206` |
| FOCOM as client | It sends its client certificate and a client-credentials bearer token, and checks the server with the SMO CA | V, `o2-focom-nfo` `582687c`, `focom/adapters/ptio2_adapter.py:48-175` |
| Database | Postgres 9.6 in the pod, volume claim `oran-o2-db-pv` | V, static overrides; chart `templates/persistent_volume.yaml` |
| Schema | SQLAlchemy below 2.0, classical mappers. `metadata.create_all(checkfirst=True)` at the start of each process. No Alembic, no schema version. A new table is created; a new column in an existing table is not. | V, `o2ims/adapter/orm.py:46-251`, `o2app/bootstrap.py:60` |
| Notifications | `SMOClient`: requests with 3 retries on 429 and 5xx, no timeout, no client certificate, the SMO CA, an optional OAuth2 password grant from `[PUBSUB]`. A failed send is logged and dropped. | V, `o2common/service/command/handler.py:59-160`, `o2common/adapter/notifications.py:44-66` |
| Periodic work | The `watcher` process is a cotyledon `ServiceManager` with one `WatcherService` (a sched loop of 10 s) | V, `o2app/entrypoints/resource_watcher.py:69-134`, `o2common/service/watcher/worker.py:25` |
| Resource type of a server | `pserver`, ID `60cba7be-e2cd-3b8c-a7ff-16e0f10573f9` (UUID3 of the URL namespace and `pserver`). The host name is in the resource `extensions` (`hostname`). | V, `o2ims/service/auditor/pserver_handler.py:57-63,114-117`, `o2ims/adapter/clients/ocloud_client.py:671-684` |
| Tests | `tests/unit` with pytest (`tox -e code`), fixtures with in-memory SQLite and a Flask app without the auth middleware | V, `tox.ini`, `tests/conftest.py` |

### 2.3 Places of the new code

| Part | Place in the fork (commit `473f272`) |
|---|---|
| Repository | A new repository `~/pti-o2-performance` from tag `2.0.4` (`6748085`). It keeps the upstream `LICENSE` and the licence header of each file. Tag `2.0.4` has no NOTICE file (V, `git ls-tree 6748085`). |
| Base path | `get_o2ims_performance_api_base()` in `o2common/config/config.py`, value `/o2ims-infrastructurePerformance` |
| Namespace and routes | `api_ims_performance` and the routes in `o2ims/performance/views.py`, rules in `service.py`; registered in `o2ims/views/__init__.py` |
| Dictionary routes | New routes in the inventory namespace (`o2ims/performance/views.py`), entries in `dictionary.py`. The 2.0.4 resource type route stays unchanged (section 12.3). |
| Tables | SQLAlchemy Core tables in their own metadata (`o2ims/performance/schema.py`), access in `store.py`. The 2.0.4 mappers and unit of work stay unchanged. |
| PSM | A second cotyledon service in `resource_watcher.py`, beside `WatcherService`. It does not use the 10 s watcher tree, so a failed inventory probe does not stop the reports. The `watcher` container needs one new mount for the Prometheus password (section 12.3). Code: `o2ims/performance/psm.py`, `watcher_service.py`. |
| Delivery | Our own HTTP call with a timeout, because `SMOClient` has none. It uses the same SMO CA and `[PUBSUB]` OAuth2 settings. From `c74f3c5`, a callback below the `[CALLBACK]` prefix gets the callback token (section 6.4). |

The fork keeps three facts of 2.0.4 as they are. The process turns off the TLS check of outgoing HTTPS calls (`o2ims/views/authprov.py:33`). The server key is in a ConfigMap (chart `templates/serverkey.yaml`). The service account has `cluster-admin`.

## 3. Mapping to the GA&P model

| GA&P concept (clause) | Our part |
|---|---|
| Source of truth (3.9.6) | The agents (RAPL counters, 1 s) and the PDU collector (outlet counters, poll every 5 s) |
| PM job and store (3.9.5, 3.9.9) | Prometheus scrapes the sources and keeps the samples for 365 days. The scrape configuration is the realization of the preinstalled jobs. |
| Preinstalled PM job (3.9.5.3) | Two jobs that describe today's scrape (section 5.3). An IMS consumer cannot change them. |
| Consumer PM job (3.9.5.1) | A selection from the measurements that the preinstalled jobs already collect. It never changes the Prometheus configuration. |
| Retention period (3.9.11) | 365 days, the Prometheus retention (TD12) |
| PSM (3.9.0, 3.9.9) | A new process in the fork. It reads Prometheus and sends reports to the callback of each subscription. |
| Subscriber | FOCOM, through its callback |
| Performance dictionary (3.9.8) | One dictionary for each resource type, with references to 3GPP PEE measurements (section 8) |

The store is internal to the O-Cloud (GA&P 3.9.9). No O2ims route returns stored values. A consumer gets values only from reports.

## 4. API surface

### 4.1 Base paths

| API | Base path in the fork | Version |
|---|---|---|
| Performance | `/o2ims-infrastructurePerformance/v2` | 2.3.0 (v13 3.7.2) |
| Inventory (dictionary) | `/o2ims-infrastructureInventory/v1` | unchanged |

Clause 3.1.2 of v13 builds each resource URI from three parts: the API root, the API name and the major version of the API. Clause 3.7.2 sets the major version to 2 for API 2.3.0, so the path segment is `v2`. The form `v2` follows the `/v1` of the `pti-o2` inventory path. This form is assumed: ETSI GS NFV-SOL 013 clause 9.1 (named by v13 3.1.8.1) settles it.

v13 3.7.3 names the API `O2ims_infrastructurePerformance`. `pti-o2` writes its API names with a hyphen, and its later performance code uses `/o2ims-infrastructurePerformance` (V, [standards.md](standards.md), section 2). The fork keeps that form, as the inventory and monitoring paths that FOCOM uses: deviation D1 (section 12.2).

### 4.2 Performance routes

All routes of v13 table 3.7.3-1 are mandatory. Every other method on these paths returns 405.

| Path (after the base path) | Method | Request body | Success | Errors (besides 4xx and 5xx of v13 3.1.5) | Clause |
|---|---|---|---|---|---|
| `/measurementJobs` | POST | MeasurementJobRequest | 201, MeasurementJob | 400 (unknown measurement, interval below the source interval) | 3.7.4.2.3.1 |
| `/measurementJobs` | GET | none; query `filter`, `all_fields`, `fields`, `exclude_fields`, `exclude_default` | 200, MeasurementJob array | 400 (invalid filter, invalid fields, response too big) | 3.7.4.2.3.2 |
| `/measurementJobs/{measurementJobId}` | GET | none | 200, MeasurementJob | 404 | 3.7.4.3.3.2 |
| `/measurementJobs/{measurementJobId}` | PATCH | MeasurementJobUpdate, `application/merge-patch+json` | 200, MeasurementJob | 403 (preinstalled), 404, 412 (ETag) | 3.7.4.3.3.4 |
| `/measurementJobs/{measurementJobId}` | DELETE | none | 204 | 403 (preinstalled), 404, 409 (not suspended) | 3.7.4.3.3.5 |
| `/measurementJobs/{measurementJobId}/suspend` | POST | MeasurementJobSuspendRequest | 202, empty | 404, 409 (DEPRECATED) | 3.7.4.7.3.1 |
| `/measurementJobs/{measurementJobId}/resume` | POST | none | 202, empty | 404, 409 (DEPRECATED) | 3.7.4.8.3.1 |
| `/performanceServiceConfiguration` | GET | none | 200, PerformanceServiceConfiguration | none | 3.7.4.4.3.2 |
| `/performanceServiceConfiguration` | PUT | PerformanceServiceConfiguration | 200, PerformanceServiceConfiguration | 412 | 3.7.4.4.3.3 |
| `/performanceServiceConfiguration` | PATCH | PerformanceServiceConfiguration, `application/merge-patch+json` | 200, PerformanceServiceConfiguration | 412 | 3.7.4.4.3.4 |
| `/performanceSubscriptions` | POST | PerformanceSubscriptionData | 201, PerformanceSubscriptionInfo | 400 (see section 4.4) | 3.7.4.5.3.1 |
| `/performanceSubscriptions` | GET | none; the same query parameters as the job list | 200, PerformanceSubscriptionInfo array | 400 | 3.7.4.5.3.2 |
| `/performanceSubscriptions/{performanceSubscriptionId}` | GET | none | 200, PerformanceSubscriptionInfo | 404 | 3.7.4.6.3.2 |
| `/performanceSubscriptions/{performanceSubscriptionId}` | PATCH | PerformanceSubscriptionUpdateData, `application/merge-patch+json` | 200, PerformanceSubscriptionInfo | 404, 412 | 3.7.4.6.3.4 |
| `/performanceSubscriptions/{performanceSubscriptionId}` | DELETE | none | 204 | 404 | 3.7.4.6.3.5 |
| `/api_versions` (before `/v2`) and `/v2/api_versions` | GET | none | 200, API versions with 2.3.0 | none | 3.1.8 |

The lists follow these rules from `c74f3c5` (TB56):

- With no selector, or with `exclude_default`, the job list leaves out `measuredResources` and `collectedMeasurements`. The dictionary list leaves out `supportedMeasurements`. A subscription has no default exclusion in v13.
- `all_fields` gives every attribute.
- `fields` gives the identifier and the named attributes, as in 2.0.4.
- An unknown attribute name gives 400. Only the first part of a path (`a/b`) is checked, and the answer holds the full attribute `a`.
- A GET of one job or one dictionary always gives every attribute.

A PATCH of the configuration returns only the attributes whose value changed (TB57). Its ETag is the ETag of the full configuration.

Errors use the ProblemDetails type of v13 3.1.5. Each job, subscription and the configuration has an ETag. A PATCH or PUT with an `If-Match` that does not match returns 412.

### 4.3 Dictionary routes

| Path (after the inventory base path) | Method | Success | Clause |
|---|---|---|---|
| `/performanceDictionaries` | GET (the same query parameters as the job list) | 200, PerformanceDictionary array | 3.2.4.16 |
| `/performanceDictionaries/{performanceDictionaryId}` | GET | 200, PerformanceDictionary | 3.2.4.15.2.1 |
| `/resourceTypes/{resourceTypeId}/performanceDictionary` | GET | 200, PerformanceDictionary; 404 if the type has none | 3.2.4.15.2.2 |

POST, PUT, PATCH and DELETE on these paths return 405 (v13 3.2.4.15.3). The ResourceTypeInfo does not get the attribute `performanceDictionaryId` (0..1 in v13 3.2.6.2.2), see section 12.3.

### 4.4 Request rules

| Rule | Behaviour |
|---|---|
| `measurementSelectionCriteria` of a job | Key `performanceMeasurementDefinitionId`, value a comma list of definition IDs. An unknown ID returns 400. |
| `resourceScopeCriteria` of a job | Keys of ResourceInfo (v13 3.2.6.2.4), for example `resourceTypeId` or `resourceId`. No key means all resources of the qualified types. |
| `collectionInterval` of a consumer job | A whole multiple of the source interval: 1 s for CPU package energy, the PDU poll interval for server power (section 5.3). A smaller value returns 400. |
| `reportDeliveryMechanism` | NOTIFICATION is served. FILE and STREAM return 400 with a detail (decision 2 of TD10). |
| `subscriptionMode` | SAMPLE is served. TARGET_DEFINED and ON_CHANGE act as SAMPLE at the `reportInterval`, 10 s by default. The response shows the mode that is used. ON_CHANGE as SAMPLE is deviation D2. |
| `reportInterval` | 10 s or more, a whole multiple of 10 s. 0 means 10 s. A smaller value returns 400 (v13 3.7.6.2.5). |
| `suppressRedundant`, `heartbeatInterval` | Served as in v13 3.7.6.2.8. Counters change at each sample, so suppression only acts on flat series, for example a server with no load. |
| `subscriptionCriteria` | At least one of `jobCriteria`, `resourceTypeCriteria`, `resourceCriteria`, `measurementCriteria`. The criteria combine with AND (v13 3.7.6.2.7). |
| `callback` | Required for NOTIFICATION. The fork checks only the URL form: an absolute URL (IETF RFC 3986). It sends no test POST (Q5). |

## 5. Data model

### 5.1 Tables

The tables are new. They are created in the same way as the inventory tables of 2.0.4 (section 2). JSON columns hold the key value pairs.

| Table | Columns | Note |
|---|---|---|
| `perf_job` | `job_id` (UUID, key), `consumer_job_id`, `state`, `status`, `collection_interval`, `resource_scope` (JSON), `measurement_selection` (JSON), `preinstalled`, `qualified_resource_types` (JSON), `extensions` (JSON), `suspend_start`, `suspend_end`, `created_at`, `updated_at`, `deprecated_at`, `etag` | One row for each job |
| `perf_job_resource` | `job_id`, `resource_id`, `resource_type_id`, `added_at`, `removed_at` | The history of `measuredResources` (v13 3.7.6.2.2) |
| `perf_job_measurement` | `job_id`, `definition_id`, `added_at`, `removed_at` | The history of `collectedMeasurements` |
| `perf_job_pause` | `job_id`, `start`, `end` | Each suspended span, for the report marks (section 6.5) |
| `perf_subscription` | `subscription_id` (UUID, key), `consumer_subscription_id`, `criteria` (JSON), `mechanism`, `callback`, `mode`, `report_interval`, `suppress_redundant`, `heartbeat_interval`, `cursor` (end of the last delivered window), `sequence`, `failures`, `next_try_at`, `created_at`, `etag` | `cursor` to `failures` are internal and never in the API |
| `perf_config` | `retention_days` (365), `extensions` (JSON), `etag` | One row |
| `perf_dictionary` | `dictionary_id` (UUID, key), `resource_type_id`, `version`, `schema_version`, `vendor_software_product`, `supported_interfaces` | One row for each resource type with measurements |
| `perf_definition` | `definition_id` (UUID, key), `dictionary_id`, `measurement_id`, `standard_reference`, `definition` (JSON, the fields of TS 32.404 clause 3.3), `extensions` (JSON), `source_query`, `source_interval`, `kind` | `source_query` and `source_interval` are internal (section 8.2) |

`retentionPeriod` is the Prometheus retention, 365 days, set in the Prometheus chart (TD12). A PUT or PATCH with another value returns 400 (Q6). The detail names the Prometheus chart. v13 3.7.6.2.4 note 1 allows a minimum limit. The refusal of a larger value is deviation D5.

### 5.2 Job states and statuses

States and statuses are those of GA&P 3.9.5.2 and v13 3.7.6.3.3.

```mermaid
stateDiagram-v2
    [*] --> ACTIVE: POST measurementJobs, or preinstalled at start
    ACTIVE --> SUSPENDED: POST suspend (now, or at startWindowTime)
    SUSPENDED --> ACTIVE: POST resume, or endWindowTime reached
    SUSPENDED --> DEPRECATED: DELETE
    DEPRECATED --> [*]: retention period passed
```

| State | Status | Condition |
|---|---|---|
| ACTIVE | RUNNING | Each measured resource has samples in the last report window. |
| ACTIVE | DEGRADED | Some measured resources have no samples in the last report window. |
| ACTIVE | FAILED | No measured resource has samples, or the store does not answer after the retries. |
| SUSPENDED | IDLE | Always |
| DEPRECATED | PENDING_DELETE | Always. The row goes after `deprecated_at` plus the retention period, when the store holds no sample of the job time any more (GA&P 3.9.11). |

| Request | Result |
|---|---|
| PATCH or DELETE of a preinstalled job | 403 |
| DELETE of an ACTIVE job | 409 |
| Suspend or resume of a DEPRECATED job | 409 |
| Suspend of a SUSPENDED job, resume of an ACTIVE job | 202, no change |
| PATCH of `measurementSelectionCriteria` or `resourceScopeCriteria` | New rows in `perf_job_resource` and `perf_job_measurement`; old rows get `removed_at` |

A consumer job does not collect. Its state controls only the reports: the PSM sends no samples of a suspended span. Prometheus keeps the samples, because the preinstalled jobs collect them.

### 5.3 Preinstalled jobs

The fork creates two jobs at start if they do not exist. A job has one `collectionInterval` (v13 3.7.6.2.2), and the two sources have different intervals (Q2).

| Job | `consumerPerformanceJobId` | `collectionInterval` | Measurements | Measured resources |
|---|---|---|---|---|
| CPU package energy | `preinstalled-cpu-energy` | 1 | Section 8.2, row 1 | Each compute node with an agent target in Prometheus |
| Server power | `preinstalled-server-power` | The PDU poll interval: 1 since 2026-12-20, 5 before | Section 8.2, rows 2 to 4 | Each compute node with `ocloud_telemetry_pdu_server_connected` equal to 1 |

The PDU poll interval is the key `pdu_interval` of the section `[PROMETHEUS]` in `o2app.conf` (section 6.3). At start the fork writes it to the job and to the source interval of rows 2 to 4 of section 8.2. The move to 1 s polling then needs a change of this key and a restart, no code change.

The PSM updates the measured resources of both jobs once a minute, from the inventory and from the Prometheus series.

## 6. Report service (PSM)

### 6.1 Timing

| Item | Value |
|---|---|
| Tick | Every 1 s, in one PSM process |
| Report times | Whole multiples of `reportInterval` on the Unix clock |
| Lag | 10 s. A report at time T covers the window (T minus 20 s, T minus 10 s]. |
| Source of the lag | The PDU collector stamps the poll time, and Prometheus receives the sample up to 5 s later (scrape every 5 s, [prometheus-app.md](../3-operations/prometheus-app.md), section 11). A window must be complete before the PSM reads it. |
| Window edges | Prometheus 3 range selectors are left-open, so the window (start, end] holds each sample exactly once (assumed: test U8 settles it). |

### 6.2 Queries

The PSM reads raw samples with an instant query of a range selector, `GET /api/v1/query?query=<selector>[<window>s]&time=<end>`. The result holds each stored sample with its own timestamp, as in the check of [prometheus-app.md](../3-operations/prometheus-app.md), section 11.

| Measurement | Selector |
|---|---|
| CPU package energy | `ocloud_telemetry_rapl_energy_joules_total{domain="package",node=~"<nodes>"}` |
| Server energy | `ocloud_telemetry_pdu_outlet_energy_joules_total{server=~"<servers>"}` |
| Server power | `ocloud_telemetry_pdu_outlet_power_watts{server=~"<servers>"}` |
| Server connected | `ocloud_telemetry_pdu_server_connected{server=~"<servers>"}` |

`<nodes>` and `<servers>` are the names of the measured resources, from the inventory. Batching: one query for each selector and window, for all resources and all subscriptions that need that window. The PSM caches the result for the tick. A report window of 10 s at 1 s gives about 10 samples for each socket.

### 6.3 Access to Prometheus

| Item | Value |
|---|---|
| URL | `http://ocloud-prometheus.ocloud-telemetry.svc:9090`, the ClusterIP Service of TD90 |
| User | `o2ims`, a second user in the Prometheus `web.yml` (TD90). This is a later Telemetry change: the Secret `ocloud-prometheus-web` gets a second bcrypt line, made by Ravi. |
| Settings | The section `[PROMETHEUS]` of `o2app.conf`: `url`, `user`, `password_file`, `pdu_interval`. `o2app.conf` holds no password, because the chart puts it in a ConfigMap (section 2.2). |
| Password in the PSM | A Kubernetes Secret `oran-o2-prometheus` in the namespace `oran-o2`, key `password`. The `watcher` container mounts it read-only at `/secrets/prometheus/password`, the value of `password_file` (Q9, chart change in section 12.3). |
| Timeout | 5 s for each query |
| Retries | 2, after 1 s and 2 s, inside the same tick |

### 6.4 Delivery and the exception cases of v13 2.1.7.2.6

| Case | Behaviour |
|---|---|
| Normal | POST of the report JSON to the callback, timeout 5 s. A 2xx moves the `cursor` to the window end and adds 1 to `sequence`. |
| Callback token (D8, from `c74f3c5`) | The section `[CALLBACK]` of `o2app.conf` has `token_prefix` and `token_file`. Only an `https` callback below the prefix gets the token, as a bearer token. The PSM reads the file at each POST, so a new token needs no restart. The chart default of the prefix is empty, so no callback gets a token. Without a token file, the POST has no token. If `[PUBSUB]` has an `smo_auth_url`, the OAuth2 token replaces the callback token. The live count of that setting was 0 on 2026-12-18. |
| Redirect (from `c74f3c5`) | A 3xx is a failed delivery. The PSM never follows it. |
| Log (from `c74f3c5`) | One line for each try, with the subscription ID, the sequence and the HTTP status: `report sent` (INFO), `report refused, will retry` or `report not delivered, will retry` (WARNING). No line holds the callback address or the token. |
| CONNECTION LOST (callback unreachable or not 2xx) | The `cursor` does not move. The PSM tries again after 10 s, then doubles the wait up to 300 s. The data stays in Prometheus, so the PSM holds no copy. |
| Recovery | The PSM sends the missed windows in time order, at most 6 reports in each tick. This prevents a data storm (v13 2.1.7.2.6). |
| Backlog limit | 24 h, the key `backlogLimitSeconds` in the `extensions` of the configuration (Q4). The PSM keeps only the `cursor` (the end of the last sent window) for each subscription, and builds each missed report again from Prometheus. If the `cursor` is older than the limit, the PSM skips to the current window. It sends one report that marks the skipped span as unavailable, reason `backlog_dropped`. |
| DATA UNAVAILABLE (store down after the retries) | The PSM sends the report with every measurement marked unavailable, reason `store_unreachable`. The job status becomes FAILED. |
| DATA UNAVAILABLE (no sample of one resource) | The report marks that resource and measurement as unavailable, reason `no_samples`. The job status becomes DEGRADED. |
| PM JOB FAILURES | The job status shows FAILED or DEGRADED in GET. The IMS raises no alarm (Q7): deviation D3. |
| Duplicates | Delivery is at least once. FOCOM drops a report with a `sequence` that it already has. |

### 6.5 Suspect intervals

The report marks a span as suspect in these cases:

| Reason | Span |
|---|---|
| `job_resumed` | From the resume time to the end of that collection interval (GA&P 3.9.5.2, figure 3.9-1a) |
| `counter_reset` | Between the two samples where a counter value goes down: an agent or collector restart sets the counter to 0 ([metrics-catalog.md](../2-interfaces/metrics-catalog.md), section 9) |
| `server_disconnected` | Where `server_connected` is 0. The samples of that span are left out. |

## 7. Report JSON

### 7.1 Fields

v13 defines no notification for this API (3.7.5) and leaves the format open (notes under 3.7.6.2.5 and 3.7.6.2.6). The format is ours, version `1.0`.

| Field | Type | Meaning |
|---|---|---|
| `reportFormat` | string | `ocloud-perf-report/1.0` |
| `reportId` | UUID | Unique for each report |
| `performanceSubscriptionId`, `consumerPerformanceSubscriptionId` | string | From the subscription |
| `sequence` | integer | 1 for the first report of the subscription, then plus 1 |
| `window` | object | `start` and `end`, Unix seconds; samples are in (start, end] |
| `generatedAt` | number | Unix seconds |
| `measurements[]` | array | One entry for each measurement definition in the report |
| `>performanceMeasurementDefinitionId`, `>measurementId`, `>unit`, `>kind` | strings | From the dictionary. `kind` is `counter` or `gauge`. |
| `>performanceMeasurementJobIds` | array | The jobs that cover this measurement for the subscription |
| `>resources[]` | array | `resourceId`, `resourceName`, `series[]` |
| `>>series[]` | array | `labels` (for example `socket` or `outlet`) and `samples`: pairs of Unix seconds (ms precision) and value |
| `unavailable[]` | array | `resourceId`, `performanceMeasurementDefinitionId`, `start`, `end`, `reason` |
| `suspect[]` | array | `resourceId`, `performanceMeasurementDefinitionId`, `start`, `end`, `reason` |

The samples are the raw stored samples, not the energy of the window. FOCOM interpolates the counters at the edges of a run window, as ETHOS does with Prometheus.

### 7.2 Example

The values are not real.

```json
{
  "reportFormat": "ocloud-perf-report/1.0",
  "reportId": "5f0c2b7e-1111-4a6b-9c2d-000000000001",
  "performanceSubscriptionId": "c3a1d2e4-2222-4b5c-8d9e-000000000002",
  "consumerPerformanceSubscriptionId": "focom-energy",
  "sequence": 42,
  "window": {"start": 1766040000.0, "end": 1766040010.0},
  "generatedAt": 1766040020.031,
  "measurements": [
    {
      "performanceMeasurementDefinitionId": "0b7a6c51-3333-4e1f-a2b3-000000000003",
      "measurementId": "OCloud.CpuPackageEnergy",
      "unit": "J",
      "kind": "counter",
      "performanceMeasurementJobIds": ["9d8e7f60-4444-4c3d-b5a6-000000000004"],
      "resources": [
        {
          "resourceId": "e1f2a3b4-5555-4d6e-9f70-000000000005",
          "resourceName": "kepler",
          "series": [
            {"labels": {"socket": "0"}, "samples": [[1766040001.002, 812345.125], [1766040002.001, 812409.5]]},
            {"labels": {"socket": "1"}, "samples": [[1766040001.002, 790112.25], [1766040002.001, 790175.0]]}
          ]
        }
      ]
    },
    {
      "performanceMeasurementDefinitionId": "1c8b7d62-6666-4f2a-b3c4-000000000006",
      "measurementId": "OCloud.ServerEnergy",
      "unit": "J",
      "kind": "counter",
      "performanceMeasurementJobIds": ["aa9f8071-7777-4d4e-c6b7-000000000007"],
      "resources": [
        {
          "resourceId": "e1f2a3b4-5555-4d6e-9f70-000000000005",
          "resourceName": "kepler",
          "series": [
            {"labels": {"outlet": "6"}, "samples": [[1766040000.397, 856800.0], [1766040005.401, 858100.0]]}
          ]
        }
      ]
    }
  ],
  "unavailable": [
    {"resourceId": "e1f2a3b4-5555-4d6e-9f70-000000000005", "performanceMeasurementDefinitionId": "1c8b7d62-6666-4f2a-b3c4-000000000006",
     "start": 1766040005.401, "end": 1766040010.0, "reason": "no_samples"}
  ],
  "suspect": []
}
```

## 8. Dictionary

### 8.1 Standards

| Measurement | Unit | Method | Measured object | Clause |
|---|---|---|---|---|
| `PEE.AvgPower`, `PEE.MinPower`, `PEE.MaxPower` | W, real | SI (status inspection) | ManagedElement | TS 28.552 V20.4.0, 5.1.1.19.2.1 to 5.1.1.19.2.3 |
| `PEE.Energy` (optional subcounter `PEE.Energy.EnergySupply`, new in Release 20) | kWh, real | SI | ManagedElement | TS 28.552 V20.4.0, 5.1.1.19.3 |
| NF energy consumption, `ECNF` | J, integer, cumulative | KPI | not stated in the text | TS 28.554 V20.3.0, 6.7.3.1.1 |

Facts that limit the mapping (V, read on 2026-12-18 in `~/research/3gpp/`):

1. TS 28.552 5.1.1.19.1 makes the PEE measurements valid for a 5G physical network function (PNF).
2. TS 28.310 V20.1.0 6.3.2.1 makes the NFVI node the finest grain of an energy measurement. Embedded or external sensors measure it.
3. TS 28.554 6.7.3.1.5 to 6.7.3.1.7 name TS 28.552 5.1.1.19.3 as the measurement of the NFVI node energy.
4. TS 28.552 has no CPU package or component energy measurement. No 3GPP text names an O-Cloud.
5. TS 28.554 6.7.3.4.2 note 1 gives the factor 3 600 000 from kWh to J.

An O-Cloud compute node is thus an NFVI node, and the PDU outlet is its external sensor (assumed: O-RAN WG6 terms, not in these specifications). CPU package energy is our own measurement. It refers to the PEE family but is not a PEE measurement.

### 8.2 Entries

Resource type: `pserver` (`60cba7be-e2cd-3b8c-a7ff-16e0f10573f9`), the physical server type of 2.0.4. The PSM maps the Prometheus label `node` and `server` to the `pserver` resource whose `extensions.hostname` is equal. The socket and the outlet are labels of a series, not resources (Q10).

| Row | `measurementId` | Unit | Kind | `standardReference` | Prometheus source | Source interval |
|---|---|---|---|---|---|---|
| 1 | `OCloud.CpuPackageEnergy` | J | counter, per socket | Vendor measurement. Related: TS 28.554 6.7.3.1.4 (energy share from CPU use). No PEE equivalent. | `ocloud_telemetry_rapl_energy_joules_total{domain="package"}` | 1 s |
| 2 | `OCloud.ServerEnergy` | J | counter, per outlet | TS 28.552 5.1.1.19.3 `PEE.Energy`, standard unit kWh. The PEE value for a period is the sum over the outlets of the counter increase, divided by 3 600 000 (TS 28.554 6.7.3.4.2 note 1). | `ocloud_telemetry_pdu_outlet_energy_joules_total` | PDU poll interval |
| 3 | `OCloud.ServerPower` | W | gauge, per outlet | TS 28.552 5.1.1.19.2 `PEE.AvgPower`, `PEE.MinPower`, `PEE.MaxPower`: the mean, minimum and maximum of the samples of a period | `ocloud_telemetry_pdu_outlet_power_watts` | PDU poll interval |
| 4 | `OCloud.ServerPduConnected` | 1 | gauge | None. It marks which servers have PDU data (decision 7 of TD10). | `ocloud_telemetry_pdu_server_connected` | PDU poll interval |

The `definition` column holds the fields a) to h) of TS 32.404 clause 3.3. These are the description, collection method, condition, result and unit, name, measured object class, switching technology and generation. The report samples stay in the source unit (J and W). The dictionary entry of row 2 gives the standard unit of `PEE.Energy` (kWh) and the factor 3 600 000. FOCOM computes the PEE values from the samples.

DRAM energy (`domain="dram"`), role CPU time and the RU outlets are not in the dictionary. RU power stays outside O2ims (decision 7 of TD10).

### 8.3 Relation to `pm-dictionary/`

`pm-dictionary/ocloud-du-pm-dictionary.json` (version 0.2.0) uses the O-Cloud energy saving TR as reference and an own JSON form. The file stays until the fork dictionary is live (Q8). The code round then makes the fork dictionary the source and replaces the file with an export of it.

## 9. Sequence

```mermaid
sequenceDiagram
    participant FO as FOCOM
    participant API as pti-o2 fork, performance API
    participant DB as Postgres
    participant PSM as PSM
    participant PR as Prometheus
    participant SRC as Agents and PDU collector
    Note over API,DB: At start: two preinstalled jobs, ACTIVE, RUNNING
    loop every 1 s and 5 s
        PR->>SRC: scrape /metrics
        SRC-->>PR: counters (PDU with poll time)
    end
    FO->>API: GET /measurementJobs
    API->>DB: read jobs
    API-->>FO: 200, the preinstalled jobs
    FO->>API: POST /performanceSubscriptions (jobCriteria, NOTIFICATION, SAMPLE, 10 s, callback)
    API->>DB: store subscription, cursor
    API-->>FO: 201 PerformanceSubscriptionInfo
    loop every 10 s
        PSM->>DB: due subscriptions and their cursors
        PSM->>PR: query raw samples of the window (basic auth, user o2ims)
        PR-->>PSM: samples with timestamps
        PSM->>FO: POST callback, report JSON
        FO-->>PSM: 204
        PSM->>DB: cursor to window end, sequence plus 1
    end
```

## 10. Deployment path

Ravi ran steps 1 to 7 on 2026-12-18. The results are in section 11.2. Nobody ran the rollback of section 10.8. The sources are the StarlingX application command guide (stx-docs `admin-application-commands-and-helm-overrides.rst:366`), the sysinv source of `r/stx.10.0` (`08730f8`) and the `o2-focom-nfo` repository at `582687c` (read only).

### 10.1 Hosts and access

| Host | Address | Shell | Reaches |
|---|---|---|---|
| KVM (`oai-gnb-KVM`, the ETHOS VM) | 192.168.8.78 | bash | StarlingX with `kubectl`, FOCOM and the NFO on NodePorts 30502 and 30503, ETHOS on `127.0.0.1:8081`, controller-1 through galileo |
| controller-1 (the active controller) | 10.10.10.2, from the KVM with `ssh -J root@192.168.8.35 sysadmin@10.10.10.2` | bash, then `source /etc/platform/openrc` | `system` commands |
| zhongkui (the SMO server) | 192.168.8.69 | zsh | the SMO cluster with `kubectl`: FOCOM in namespace `o2`, Keycloak in namespace `smo-auth` |
| Browser | `https://bmw.ece.ntust.edu.tw` | - | the lab registry (Quay) web UI |

FOCOM runs as the Deployment `focom` in namespace `o2` on zhongkui (`o2-focom-nfo` `deploy/focom/deployment.yaml`). Its O2ims material exists only in that pod (decision D3 of the `o2-focom-nfo` design):

| Item | Value | Source in `o2-focom-nfo` |
|---|---|---|
| O2ims base URL | `https://10.10.10.2:30205` | `docs/2-operations/focom-deployment.md`, IMS registration |
| FOCOM IMS record id | `75b9f216-1a49-40be-8973-468cf9b28790` (a random id, not the O-Cloud id) | `focom/routes/ims.py` (`uuid.uuid4()`), `docs/2-operations/o2-demo-guide.md` |
| O-Cloud id, resource pool id | `484d3dde-a792-493f-9aca-789888c13f43` | `docs/4-deployment-guide/appendix-lab-parameters.md` |
| Deployment Manager id | `3e68fdf5-89f0-3ebb-ad3f-0ac8793d24b2` | same appendix |
| CA, client certificate, client key | `/etc/focom/tls/smo-ca.crt`, `focom.crt`, `focom.key` in the pod, from the Secret `focom-ims-tls` | `focom/config.py`, `deploy/focom/deployment.yaml` |
| OAuth2 token | Keycloak `http://keycloak.smo-auth.svc.cluster.local:8080`, realm `o2`, client `focom`, client credentials grant. NodePort 31281 on zhongkui. | `deploy/keycloak/keycloak.yaml`, `docs/1-overview/PROJECT-STATE.md` |
| OAuth2 client secret | `/etc/focom/oauth/client-secret` in the pod, from the Secret `focom-oauth` | `deploy/focom/deployment.yaml` |
| FOCOM API | `https://192.168.8.69:30502`, CA `~/smo-pki/smo-ca.crt`, token `~/smo-pki/focom-token` on the KVM | `docs/4-deployment-guide/appendix-lab-parameters.md` |
| NFO API | `https://192.168.8.69:30503`, token `~/smo-pki/nfo-token` on the KVM, header `O2dms-Deployment-Manager-Id` | `nfo/src/o2dms_nfo/deps.py:28` |

FOCOM has no route for O2ims subscriptions or for the performance API. The script of section 10.2 therefore runs in the FOCOM pod, with FOCOM's own files. It prints identifiers, callbacks, versions and states only. It never prints the token or the secret.

### 10.2 Check script for zhongkui

The script is the block below. The KVM extracts it from this document and copies it to zhongkui. A pasted heredoc is not used, because `md5sum` can then prove the copy.

```python
import sys, requests
T = '/etc/focom/tls/'
IMS = 'https://10.10.10.2:30205'
PERF = IMS + '/o2ims-infrastructurePerformance/v2'
with open('/etc/focom/oauth/client-secret') as f:
    secret = f.read().strip()
r = requests.post('http://keycloak.smo-auth.svc.cluster.local:8080/realms/o2/protocol/openid-connect/token',
                  data={'grant_type': 'client_credentials', 'client_id': 'focom', 'client_secret': secret}, timeout=10)
s = requests.Session()
s.cert = (T + 'focom.crt', T + 'focom.key')
s.verify = T + 'smo-ca.crt'
s.headers['Authorization'] = 'Bearer ' + r.json()['access_token']
mode = sys.argv[1]
if mode == 'subs':
    for path, key in (('/o2ims-infrastructureInventory/v1/subscriptions', 'subscriptionId'),
                      ('/o2ims-infrastructureMonitoring/v1/alarmSubscriptions', 'alarmSubscriptionId')):
        for x in sorted(s.get(IMS + path, timeout=10).json(), key=lambda x: x[key]):
            print(path.rsplit('/', 1)[1], x[key], x.get('callback'))
elif mode == 'perf':
    print(s.get(PERF + '/api_versions', timeout=10).json()['apiVersions'])
    for j in s.get(PERF + '/measurementJobs', timeout=10).json():
        print(j['consumerPerformanceJobId'], j['state'], j['status'])
elif mode == 'subscribe':
    r = s.post(PERF + '/performanceSubscriptions', timeout=10, json={
        'consumerPerformanceSubscriptionId': 'l2-check',
        'subscriptionCriteria': {'measurementCriteria': ['29be8430-3ba3-5ab5-ae38-a2d5f251c878']},
        'reportDeliveryMechanism': 'NOTIFICATION',
        'callback': 'http://127.0.0.1:18080/reports',
        'measurementReportingFrequency': {'subscriptionMode': 'SAMPLE', 'reportInterval': 10}})
    print(r.status_code, r.json().get('performanceSubscriptionId'))
elif mode == 'unsubscribe':
    print(s.delete(PERF + '/performanceSubscriptions/' + sys.argv[2], timeout=10).status_code)
```

**KVM**

```bash
sed -n '/^### 10\.2 /,/^### 10\.3 /p' ~/ocloud-telemetry-agent/docs/1-overview/o2ims-performance-design.md | sed -n '/^```python$/,/^```$/p' | sed '1d;$d' > ~/o2ims-check.py   # Expected: no output
md5sum ~/o2ims-check.py   # Expected: 6fc83ce70ab5e17d4b72a1834bf618be  /home/oai-gnb/o2ims-check.py
scp ~/o2ims-check.py ubuntu@192.168.8.69:   # Expected: o2ims-check.py 100%
```

**zhongkui**

```bash
md5sum "$HOME/o2ims-check.py"   # Expected: 6fc83ce70ab5e17d4b72a1834bf618be and the file path
```

`29be8430-3ba3-5ab5-ae38-a2d5f251c878` is the id of `OCloud.ServerEnergy` (uuid5 in `o2ims/performance/dictionary.py`, the same on every build).

### 10.3 Run order

| Step | Content | Hosts |
|---|---|---|
| 1 | L1 before | KVM, zhongkui |
| 2 | Set 1: image | KVM, browser, controller-1 |
| 3 | Set 2: Prometheus user `o2ims` | KVM |
| 4 | Set 3: Secret `oran-o2-prometheus` | KVM |
| 5 | Set 4: checks, copy, application update | KVM, controller-1 |
| 6 | L1 after | KVM, zhongkui |
| 7 | Set 5: performance checks | KVM, zhongkui |

Stop at the first line whose output differs from the expected output.

### 10.4 Step 1: L1 before

The KVM block saves the FOCOM answers and the Postgres volume, and it counts lines of `o2app.conf`. The section count comes first: it proves that the ConfigMap read works, so that a 0 in the next two lines is a real 0. The token goes to `curl` with `-H @<(...)`, so it is not in the process list. The site `o2app.conf` record of 2026-11-02 shows no `[PUBSUB]` section (`o2-focom-nfo` `docs/3-reports/2026-11-02-integration-investigation.md:860`). The count below was 0 on 2026-12-18 (verified, Ravi), so delivery uses a plain session. The zhongkui block saves the O2ims inventory and alarm subscriptions.

**KVM**

```bash
P=before; E=~/o2-evidence/o2ims-l1; mkdir -p "$E"   # Expected: no output
for r in health resource-pools resource-types alarms alarm-records; do printf '%s ' "$r"; curl -s -o "$E/$P-$r.json" -w '%{http_code}\n' --cacert ~/smo-pki/smo-ca.crt -H @<(printf 'Authorization: Bearer %s\n' "$(cat ~/smo-pki/focom-token)") "https://192.168.8.69:30502/api/v1/ims/75b9f216-1a49-40be-8973-468cf9b28790/$r"; done   # Expected: health 200, resource-pools 200, resource-types 200, alarms 200, alarm-records 200
python3 -c 'import json,sys; d = json.load(open(sys.argv[1])); print(d["healthy"], d["ims_id"])' "$E/$P-health.json"   # Expected: True 75b9f216-1a49-40be-8973-468cf9b28790
curl -s --cacert ~/smo-pki/smo-ca.crt -H @<(printf 'Authorization: Bearer %s\n' "$(cat ~/smo-pki/focom-token)") https://192.168.8.69:30502/api/v1/deployment-managers/3e68fdf5-89f0-3ebb-ad3f-0ac8793d24b2/verify | python3 -c 'import json,sys; d = json.load(sys.stdin); print(d["result"], d["failedFields"])'   # Expected: match []
kubectl -n oran-o2 get pvc oran-o2-db-pv -o jsonpath='{.metadata.uid} {.status.phase} {.spec.storageClassName} {.status.capacity.storage}{"\n"}' | tee "$E/$P-pvc.txt"   # Expected: a UID, Bound general 10Gi
kubectl -n oran-o2 get configmap oran-o2-application-config -o jsonpath='{.binaryData.config\.json}' | base64 -d | grep -c '^\['   # sections of o2app.conf. Expected: 6
kubectl -n oran-o2 get configmap oran-o2-application-config -o jsonpath='{.binaryData.config\.json}' | base64 -d | grep -c -E '^\s*smo_auth_url\s*=\s*\S'   # counts only. Expected: 0
kubectl -n oran-o2 get configmap oran-o2-application-config -o jsonpath='{.binaryData.config\.json}' | base64 -d | grep -c '^\[PROMETHEUS\]'   # Expected: 0
```

If the `smo_auth_url` count is 1, the report service first fetches an OAuth2 token with the `[PUBSUB]` settings. Continue, and read the watcher log if no report arrives in step 7.

**zhongkui**

```bash
kubectl -n o2 exec -i deploy/focom -- python - subs < "$HOME/o2ims-check.py" > "$HOME/o2ims-subs-before.txt"; echo $?   # Expected: 0
cat "$HOME/o2ims-subs-before.txt"   # Expected: one line per subscription: subscriptions or alarmSubscriptions, the id, the callback URL. No line is valid.
```

### 10.5 Step 2: set 1, image

The registry creates the repository as private at the first push. StarlingX pulls an image of an unknown registry without credentials (sysinv `conductor/kube_app.py:3643-3648`), so the repository must be public, as `ravi/ocloud-telemetry-agent` is (TD84).

**KVM**

```bash
docker login bmw.ece.ntust.edu.tw   # asks for the user and the password. Expected: Login Succeeded
docker push bmw.ece.ntust.edu.tw/ravi/pti-o2-performance:473f272   # Expected last line: 473f272: digest: sha256:... size: ...
docker logout bmw.ece.ntust.edu.tw   # Expected: Removing login credentials for bmw.ece.ntust.edu.tw
```

**Browser**

1. Open `https://bmw.ece.ntust.edu.tw/repository/ravi/pti-o2-performance?tab=settings`.
2. In "Repository Visibility", click "Make Public".
3. Confirm the dialog. Expected: the page shows that the repository is public.

**KVM, then controller-1** (the same two lines on each host)

```bash
T=$(curl -s -m 10 "https://bmw.ece.ntust.edu.tw/v2/auth?service=bmw.ece.ntust.edu.tw&scope=repository:ravi/pti-o2-performance:pull" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("token") or d.get("access_token"))')   # anonymous pull token. Expected: no output
curl -s -m 10 -o /dev/null -w '%{http_code}\n' -I -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json' https://bmw.ece.ntust.edu.tw/v2/ravi/pti-o2-performance/manifests/473f272   # Expected: 200
```

On controller-1, run `export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt` first, because `python3` there fails the registry certificate without it (recorded on 2026-12-17, [starlingx-app.md](../3-operations/starlingx-app.md), section 2).

### 10.6 Step 3: set 2, Prometheus user o2ims

The web config holds bcrypt hashes only. The script reads both password files and prints neither. Prometheus reads the changed web config file without a restart (verified on 2026-12-18 by the 200 of the new user).

**KVM**

```bash
PERF_PW=$HOME/.ocloud-prometheus-o2ims-password   # Expected: no output
[ -e "$PERF_PW" ] || (umask 077; openssl rand -hex 24 | tr -d '\n' > "$PERF_PW")   # makes the file once. Expected: no output
stat -c '%a %s' "$PERF_PW"   # Expected: 600 48
(umask 077; kubectl -n ocloud-telemetry get secret ocloud-prometheus-web -o yaml > ~/o2-evidence/ocloud-prometheus-web-before-o2ims.yaml)   # backup, bcrypt hash only. Expected: no output
python3 -W ignore -c 'import crypt, os; h = lambda f: crypt.crypt(open(os.path.expanduser(f)).read().strip(), crypt.mksalt(crypt.METHOD_BLOWFISH)); print("basic_auth_users:\n  ethos: " + h("~/.ocloud-prometheus-password") + "\n  o2ims: " + h("~/.ocloud-prometheus-o2ims-password"))' | kubectl -n ocloud-telemetry create secret generic ocloud-prometheus-web --from-file=web.yml=/dev/stdin --dry-run=client -o yaml | kubectl replace -f -   # Expected: secret/ocloud-prometheus-web replaced
sleep 90; WORKER=$(kubectl -n ocloud-telemetry get pod -l app=ocloud-prometheus -o jsonpath='{.items[0].status.hostIP}'); echo "$WORKER"   # the kubelet updates the mounted file. Expected: 192.168.206.223 or 192.168.206.202
curl -s -m 10 -o /dev/null -w '%{http_code}\n' "http://$WORKER:30909/api/v1/query?query=up"   # Expected: 401
curl -s -m 10 -K <(printf 'user = "o2ims:%s"\n' "$(cat "$PERF_PW")") -o /dev/null -w '%{http_code}\n' "http://$WORKER:30909/api/v1/query?query=up"   # Expected: 200
curl -s -m 10 -K <(printf 'user = "ethos:%s"\n' "$(cat ~/.ocloud-prometheus-password)") -o /dev/null -w '%{http_code}\n' "http://$WORKER:30909/api/v1/query?query=up"   # ETHOS still works. Expected: 200
```

### 10.7 Step 4: set 3, Secret oran-o2-prometheus

**KVM**

```bash
kubectl -n oran-o2 create secret generic oran-o2-prometheus --from-file=password="$HOME/.ocloud-prometheus-o2ims-password"   # Expected: secret/oran-o2-prometheus created
kubectl -n oran-o2 get secret oran-o2-prometheus -o go-template='{{range $k, $v := .data}}{{$k}}{{"\n"}}{{end}}'   # key names only. Expected: password
```

### 10.8 Step 5: set 4, checks, copy and update

The update recreates the `o2api` pod (strategy Recreate). For a short time, O2ims does not answer. In the pod, only the `o2api` container serves anything of O2dms: the `deploymentManagers` records with the `native_k8sapi` profile, in the inventory API. 2.0.4 does not register the `o2dms` lifecycle API (`o2ims/views/__init__.py:31-35`). The `helmcli` container exists only with `o2dms.helm_cli_enable`, which is false. The NFO deploys through the Kubernetes API at `https://10.10.10.2:6443`, not through this pod. The two checks below make sure that no test run and no NF deployment is active.

The Postgres data survives the pod recreate. It is on the PersistentVolumeClaim `oran-o2-db-pv` (storage class `general`, ReadWriteOnce, 10Gi), mounted at `/var/lib/postgresql/data`, with `PGDATA` below it (chart `templates/persistent_volume.yaml`, `templates/deployment.yaml:63-71`, `values.yaml` `db.persistence: true`). The only `emptyDir` is the `helmcli` share.

**KVM**

```bash
curl -s -m 5 http://127.0.0.1:8081/lock | grep -o '"held":false'   # ETHOS testbed lock (ravi-ethos-rApp api/routers/platform.py). Expected: "held":false
curl -s --cacert ~/smo-pki/smo-ca.crt -H @<(printf 'Authorization: Bearer %s\n' "$(cat ~/smo-pki/nfo-token)") -H "O2dms-Deployment-Manager-Id: 3e68fdf5-89f0-3ebb-ad3f-0ac8793d24b2" https://192.168.8.69:30503/o2dms/v1/nfdeployments | python3 -c 'import json,sys; d = json.load(sys.stdin)["items"]; print(len(d), "deployments,", sum(i["phase"] in ("PENDING", "INSTANTIATING", "TERMINATING") for i in d), "in progress")'   # Expected: N deployments, 0 in progress
md5sum ~/oran-o2-24.09-25.perf1.tgz   # Expected: 87d15ebce926e8d846cc6aac68a9bef2  /home/oai-gnb/oran-o2-24.09-25.perf1.tgz
scp -J root@192.168.8.35 ~/oran-o2-24.09-25.perf1.tgz sysadmin@10.10.10.2:   # Expected: oran-o2-24.09-25.perf1.tgz 100%
```

`phase` values come from `o2-focom-nfo` `nfo/src/o2dms_nfo/models.py:59-67`.

**controller-1**

```bash
source /etc/platform/openrc   # Expected: no output
md5sum ~/oran-o2-24.09-25.perf1.tgz   # Expected: 87d15ebce926e8d846cc6aac68a9bef2  /home/sysadmin/oran-o2-24.09-25.perf1.tgz
system application-show oran-o2 | grep -E " app_version | status "   # Expected: app_version 24.09-25, status applied
system helm-override-show oran-o2 oran-o2 oran-o2 | grep -c "o2service"   # do not print the whole output: it holds keys. Expected: 0
system helm-override-show oran-o2 oran-o2 oran-o2 | grep -c "persistence: false"   # Expected: 0
system application-update -n oran-o2 -v 24.09-25.perf1 --reuse-user-overrides true ~/oran-o2-24.09-25.perf1.tgz   # Expected: a table with app_version 24.09-25.perf1 and status updating
for i in $(seq 1 90); do s=$(system application-list | awk -F'|' '/ oran-o2 /{print $3 "|" $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; sleep 10; done   # Expected last line: 24.09-25.perf1 | applied | completed
```

If an `o2service` count is above 0, stop: a user override sets the image, and the static override has no effect. If the `persistence` count is above 0, stop: the database is not on the volume. If the update fails, sysinv goes back to 24.09-25 by itself (`_perform_app_recover`, `conductor/kube_app.py:1938`).

Rollback to the shipped version:

**controller-1**

```bash
ls /usr/local/share/applications/helm/ | grep '^oran-o2-'   # the shipped bundle (sysinv constants.py:1908). Expected: oran-o2-24.09-25.tgz
system application-update -n oran-o2 -v 24.09-25 --reuse-user-overrides true /usr/local/share/applications/helm/oran-o2-24.09-25.tgz   # Expected: a table with status updating
```

Then run the same loop. Expected last line: `24.09-25 | applied | completed`. The new tables, the volume and the Secret stay. 2.0.4 reads none of them.

### 10.9 Step 6: L1 after

**KVM:** run the KVM block of section 10.4 again with `P=after`. Expected: the same outputs, except the section count, which is now 7, and the `[PROMETHEUS]` count, which is now 1. A 502 on the first call can occur while the new pod starts. Run the block again. Then compare:

```bash
cmp ~/o2-evidence/o2ims-l1/before-pvc.txt ~/o2-evidence/o2ims-l1/after-pvc.txt && echo "same volume"   # Expected: same volume
python3 - <<'PY'
import json, os
E = os.path.expanduser('~/o2-evidence/o2ims-l1/')
def load(p, r): return json.load(open(f'{E}{p}-{r}.json'))
for r, key, field in (('resource-pools', 'resource_pools', 'resourcePoolId'), ('resource-types', 'resource_types', 'resourceTypeId')):
    a, b = ({x[field] for x in load(p, r)[key]} for p in ('before', 'after'))
    print(r, 'same' if a == b else f'DIFFERENT: {sorted(a ^ b)}')
for r, key in (('alarms', 'alarms'), ('alarm-records', 'alarm_records')):
    print(r, len(load('before', r)[key]), len(load('after', r)[key]))
PY
# Expected: resource-pools same, resource-types same, then two lines of alarm counts (an alarm of the update itself can add one)
```

**zhongkui**

```bash
kubectl -n o2 exec -i deploy/focom -- python - subs < "$HOME/o2ims-check.py" > "$HOME/o2ims-subs-after.txt"; echo $?   # Expected: 0
diff "$HOME/o2ims-subs-before.txt" "$HOME/o2ims-subs-after.txt" && echo "subscriptions unchanged"   # Expected: subscriptions unchanged
```

### 10.10 Step 7: set 5, performance checks

**KVM**

```bash
kubectl -n oran-o2 get deploy o2api -o jsonpath='{range .spec.template.spec.containers[*]}{.name}={.image}{"\n"}{end}'   # Expected: postgres and redis unchanged; o2pubsub, watcher and o2api = registry.local:9001/bmw.ece.ntust.edu.tw/ravi/pti-o2-performance:473f272
kubectl -n oran-o2 exec deploy/o2api -c watcher -- ls /secrets/prometheus   # Expected: password
sleep 120; kubectl -n oran-o2 exec deploy/o2api -c postgres -- sh -c 'psql -U "$POSTGRES_USER" -d o2ims -tAc "select consumer_job_id, state, status from perf_job order by 1"'   # Expected: preinstalled-cpu-energy|ACTIVE|RUNNING and preinstalled-server-power|ACTIVE|RUNNING
```

`psql` takes the user from the container environment (`POSTGRES_USER`, chart `templates/deployment.yaml:61`), so nobody types a value. The application connects as `o2ims` to the database `o2ims` (`o2common/config/config.py:46`).

**zhongkui**

```bash
kubectl -n o2 exec -i deploy/focom -- python - perf < "$HOME/o2ims-check.py"   # Expected: [{'version': '2.3.0'}], then preinstalled-cpu-energy ACTIVE RUNNING and preinstalled-server-power ACTIVE RUNNING
```

The test receiver runs in the `o2api` container. The `watcher` container is in the same pod, so it reaches the receiver at `127.0.0.1:18080`. Start the receiver first. It stops after 240 s. The first report arrives 10 s to 20 s after the subscription: the end of the current window, then the lag of 10 s.

**KVM**

```bash
kubectl -n oran-o2 exec deploy/o2api -c o2api -- timeout 240 /.venv/bin/python -c 'import http.server as h, time; exec("class R(h.BaseHTTPRequestHandler):\n def do_POST(s):\n  b = s.rfile.read(int(s.headers[\"Content-Length\"])); print(time.strftime(\"%H:%M:%S\"), b[:300].decode(), flush=True); s.send_response(204); s.end_headers()"); h.HTTPServer(("127.0.0.1", 18080), R).serve_forever()'   # Expected: every 10 s one line with the time and the JSON, with "sequence" 1, 2, 3 and a "window"
```

**zhongkui**, the first line directly after the receiver starts, and the second line after the last report you need, in the same shell:

```bash
SUB=$(kubectl -n o2 exec -i deploy/focom -- python - subscribe < "$HOME/o2ims-check.py" | awk '$1 == 201 {print $2}'); echo "$SUB"   # Expected: a UUID
kubectl -n o2 exec -i deploy/focom -- python - unsubscribe "$SUB" < "$HOME/o2ims-check.py"   # Expected: 204
```

### 10.11 Before each platform patch (TB52)

sysinv replaces the fork when a StarlingX `oran-o2` bundle with a higher version arrives, because it reads `auto_update` from the bundle (TB52). Run this check before and after each platform patch.

**controller-1**

```bash
ls /usr/local/share/applications/helm/ | grep '^oran-o2-'   # Expected: oran-o2-24.09-25.tgz only
system application-show oran-o2 | grep -E " app_version | status "   # Expected: app_version 24.09-25.perf2, status applied
```

Before the patch, read the patch contents for a new `oran-o2` bundle. After the patch, a new bundle file or the version 24.09-25 means that StarlingX replaced the fork. Then run step 5 again.

### 10.12 R4 update to 24.09-25.perf2

**Status:** done on 2026-12-19 (Ravi). The results are in section 11.4. The package holds the fork changes F1 to F8 of TD91.

**Rollback mistake.** On 2026-12-19, the rollback lines ran directly after a good update, because they followed the loop of step 6. They installed `perf1` again, and a second update was necessary. In step 6, run only the lines up to the loop. The rollback now has its own section after step 7.

Stop at the first line whose output differs from the expected output. The FOCOM part of the rollout is in the FOCOM receiver design (TD91), section 11. The order of the two parts is free, because the report service sends nothing without a subscription.

| Step | Content | Hosts |
|---|---|---|
| 1 | Probe of FOCOM from a worker | KVM |
| 2 | Image push and public check | KVM, controller-1 |
| 3 | Secret `oran-o2-focom-callback` | KVM |
| 4 | L1 before, and the copy of the package | KVM |
| 5 | Override of the callback prefix | controller-1 |
| 6 | Application update | controller-1 |
| 7 | Place of the pod, L0 and L1 after | KVM |

#### Step 1: probe from a worker

The first probe of 2026-12-19 ran while the pod was on kepler. The update moves the pod to worker-0 or worker-1 (F8). The path from worker-1 is proven (section 11.4), and the path from worker-0 is not. The Prometheus pod already runs on one of the two workers, and its image has `wget`. This step changes nothing.

**KVM**

```bash
kubectl -n ocloud-telemetry get pod -l app=ocloud-prometheus -o wide   # Expected: Running, NODE worker-0 or worker-1
kubectl -n ocloud-telemetry exec deploy/ocloud-prometheus -- wget -T 5 -q -O - --no-check-certificate https://192.168.8.69:30502/health   # Expected: JSON with "status": "healthy"
```

A timeout means that the worker has no path to FOCOM. Do not update: F8 would then stop the reports. The failure table of the FOCOM receiver design, section 3.4, gives the next check. The other worker stays unproven until the pod runs there.

#### Step 2: image

The repository is public since 2026-12-18, so a new tag is public too. The check proves it.

**KVM**

```bash
docker login bmw.ece.ntust.edu.tw   # asks for the user and the password. Expected: Login Succeeded
docker push bmw.ece.ntust.edu.tw/ravi/pti-o2-performance:c74f3c5   # Expected last line: c74f3c5: digest: sha256:... size: ...
docker logout bmw.ece.ntust.edu.tw   # Expected: Removing login credentials for bmw.ece.ntust.edu.tw
```

**KVM, then controller-1** (the same two lines on each host; on controller-1, run `export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt` first)

```bash
T=$(curl -s -m 10 "https://bmw.ece.ntust.edu.tw/v2/auth?service=bmw.ece.ntust.edu.tw&scope=repository:ravi/pti-o2-performance:pull" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("token") or d.get("access_token"))')   # anonymous pull token. Expected: no output
curl -s -m 10 -o /dev/null -w '%{http_code}\n' -I -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json' https://bmw.ece.ntust.edu.tw/v2/ravi/pti-o2-performance/manifests/c74f3c5   # Expected: 200
```

#### Step 3: Secret oran-o2-focom-callback

The same token file later makes the FOCOM Secret `focom-callback-token` (namespace `o2`, key `tokens`) on zhongkui. The token is valid for the callback route only.

**KVM**

```bash
CB=$HOME/.ocloud-focom-callback-token   # Expected: no output
[ -e "$CB" ] || (umask 077; openssl rand -hex 32 | tr -d '\n' > "$CB")   # makes the file once. Expected: no output
stat -c '%a %s' "$CB"   # Expected: 600 64
kubectl -n oran-o2 create secret generic oran-o2-focom-callback --from-file=token="$CB"   # Expected: secret/oran-o2-focom-callback created
kubectl -n oran-o2 get secret oran-o2-focom-callback -o go-template='{{range $k, $v := .data}}{{$k}}{{"\n"}}{{end}}'   # key names only. Expected: token
```

#### Step 4: L1 before, and the package

**KVM** (keep this shell open for step 7)

```bash
E=~/o2-evidence/o2ims-l1-perf2; mkdir -p "$E"   # Expected: no output
l1() { for r in health resource-pools resource-types alarms alarm-records; do printf '%s ' "$r"; curl -s -o "$E/$1-$r.json" -w '%{http_code}\n' --cacert ~/smo-pki/smo-ca.crt -H @<(printf 'Authorization: Bearer %s\n' "$(cat ~/smo-pki/focom-token)") "https://192.168.8.69:30502/api/v1/ims/75b9f216-1a49-40be-8973-468cf9b28790/$r"; done; kubectl -n oran-o2 get pvc oran-o2-db-pv -o jsonpath='{.metadata.uid} {.status.phase}{"\n"}' | tee "$E/$1-pvc.txt"; }   # Expected: no output
l1 before   # Expected: five lines with 200, then the volume UID and Bound
curl -s -m 5 http://127.0.0.1:8081/lock | grep -o '"held":false'   # ETHOS testbed lock. Expected: "held":false
curl -s --cacert ~/smo-pki/smo-ca.crt -H @<(printf 'Authorization: Bearer %s\n' "$(cat ~/smo-pki/nfo-token)") -H "O2dms-Deployment-Manager-Id: 3e68fdf5-89f0-3ebb-ad3f-0ac8793d24b2" https://192.168.8.69:30503/o2dms/v1/nfdeployments | python3 -c 'import json,sys; d = json.load(sys.stdin)["items"]; print(len(d), "deployments,", sum(i["phase"] in ("PENDING", "INSTANTIATING", "TERMINATING") for i in d), "in progress")'   # Expected: N deployments, 0 in progress
md5sum ~/oran-o2-24.09-25.perf2.tgz   # Expected: 20f5cf9419ce73857e21891171aa2b5b  /home/oai-gnb/oran-o2-24.09-25.perf2.tgz
scp -J root@192.168.8.35 ~/oran-o2-24.09-25.perf2.tgz sysadmin@10.10.10.2:   # Expected: oran-o2-24.09-25.perf2.tgz 100%
```

#### Step 5: callback prefix

The token goes only to a callback below this prefix. `--reuse-values` is mandatory. Without it, the command deletes all other user overrides, also the site configuration and the certificates (`cgtsclient/v1/helm_shell.py:122-125`). The command prints all overrides with their keys, so the output goes to `/dev/null`. The override has no effect before step 6.

**controller-1**

```bash
source /etc/platform/openrc   # Expected: no output
(umask 077; system helm-override-show oran-o2 oran-o2 oran-o2 > ~/oran-o2-overrides-before-perf2.txt)   # backup, holds keys: never print or copy it. Expected: no output
keys() { system helm-override-show oran-o2 oran-o2 oran-o2 | grep -oE '(applicationconfig|servercrt|serverkey|smocacrt|affinity|nodeHostnames|o2service|tokenPrefix|persistence: false)' | sort | uniq -c; }   # names only. Expected: no output
keys   # Expected: applicationconfig, servercrt, serverkey and smocacrt, and no other name
system helm-override-update oran-o2 oran-o2 oran-o2 --reuse-values --set o2ims.callback.tokenPrefix=https://192.168.8.69:30502/api/v1/performance > /dev/null; echo $?   # Expected: 0
keys   # Expected: the same lines, and tokenPrefix
```

If `affinity` or `nodeHostnames` is in the list, stop: an override replaces the pinning of F8. If `o2service` or `persistence: false` is in the list, stop, for the reasons in section 10.8. If a name is absent after the update, do not run step 6. Restore the missing values from the site files first.

#### Step 6: application update

The update recreates the pod. O2ims does not answer for a short time. The database volume moves with the pod to the worker.

**controller-1**

```bash
md5sum ~/oran-o2-24.09-25.perf2.tgz   # Expected: 20f5cf9419ce73857e21891171aa2b5b  /home/sysadmin/oran-o2-24.09-25.perf2.tgz
system application-show oran-o2 | grep -E " app_version | status "   # Expected: app_version 24.09-25.perf1, status applied
system application-update -n oran-o2 -v 24.09-25.perf2 --reuse-user-overrides true ~/oran-o2-24.09-25.perf2.tgz   # Expected: a table with app_version 24.09-25.perf2 and status updating
for i in $(seq 1 90); do s=$(system application-list | awk -F'|' '/ oran-o2 /{print $3 "|" $6 "|" $7}' | tr -s ' '); echo "$(date +%T) $s"; case "$s" in *" applied "*|*failed*) break;; esac; sleep 10; done   # Expected last line: 24.09-25.perf2 | applied | completed
```

#### Step 7: checks after the update

The probe file is `$HOME/focom-reach.py` on the KVM, from the FOCOM receiver design, section 3.4. It uses no token.

**KVM** (the shell of step 4)

```bash
kubectl -n oran-o2 get pod -o wide | grep o2api   # Expected: Running, NODE worker-0 or worker-1
kubectl -n oran-o2 get deploy o2api -o jsonpath='{range .spec.template.spec.containers[*]}{.name}={.image}{"\n"}{end}'   # Expected: postgres and redis unchanged; o2pubsub, watcher and o2api = registry.local:9001/bmw.ece.ntust.edu.tw/ravi/pti-o2-performance:c74f3c5
kubectl -n oran-o2 exec deploy/o2api -c watcher -- sh -c 'ls /secrets/focom /secrets/prometheus; wc -c < /secrets/focom/token; grep -A1 "^\[CALLBACK\]" /configs/o2app.conf'   # Expected: token, password, 64, [CALLBACK], token_prefix = https://192.168.8.69:30502/api/v1/performance
kubectl -n oran-o2 exec deploy/o2api -c watcher -- printenv LOGGING_CONFIG_LEVEL   # the report lines need INFO. Expected: INFO
kubectl -n oran-o2 exec -i deploy/o2api -c watcher -- /.venv/bin/python - 192.168.8.69 30502 < "$HOME/focom-reach.py"   # L0. Expected: tcp ok from <pod address>, trust /configs/smoca.crt, /health 200, /api/v1/ims 401
l1 after   # Expected: as before. A 502 on the first call can occur while the pod starts. Run it again.
cmp "$E/before-pvc.txt" "$E/after-pvc.txt" && echo "same volume"   # Expected: same volume
for r in resource-pools:resource_pools:resourcePoolId resource-types:resource_types:resourceTypeId; do python3 -c 'import json,sys; e,s=sys.argv[1:]; f,k,i=s.split(":"); a,b=({x[i] for x in json.load(open(f"{e}/{p}-{f}.json"))[k]} for p in ("before","after")); print(f, "same" if a==b else "DIFFERENT")' "$E" "$r"; done   # Expected: resource-pools same, resource-types same
sleep 120; kubectl -n oran-o2 exec deploy/o2api -c postgres -- sh -c 'psql -U "$POSTGRES_USER" -d o2ims -tAc "select consumer_job_id, state, status from perf_job order by 1"'   # Expected: preinstalled-cpu-energy|ACTIVE|RUNNING and preinstalled-server-power|ACTIVE|RUNNING
```

After FOCOM makes its subscription, the watcher log shows one line for each report:

```bash
kubectl -n oran-o2 logs deploy/o2api -c watcher --since=5m | grep -E 'report (sent|refused|not delivered)|callback token'   # Expected: "report sent: subscription <id> sequence <n> HTTP 204" every 10 s
```

| Log text | Meaning |
|---|---|
| `report refused, will retry: ... HTTP 401` | The two Secrets hold different tokens, or the prefix does not match the callback |
| `report refused, will retry: ... HTTP 400` | FOCOM cannot accept the report. The service sends the same report again for up to 24 h, so no later report arrives. Read the FOCOM log. |
| `report refused, will retry: ... HTTP 302` | A redirect. It is never followed (F3). |
| `report not delivered, will retry: ... SSLError` | The SMO CA does not match the FOCOM certificate |
| `callback token not read` | The Secret is absent or empty. The report goes out without a token, and FOCOM answers 401. |

#### Rollback to perf1, only after a failed update

Do not paste this block after a good update. The Secret and the prefix can stay, because `perf1` reads neither.

**controller-1**

```bash
md5sum ~/oran-o2-24.09-25.perf1.tgz   # Expected: 87d15ebce926e8d846cc6aac68a9bef2  /home/sysadmin/oran-o2-24.09-25.perf1.tgz
system application-update -n oran-o2 -v 24.09-25.perf1 --reuse-user-overrides true ~/oran-o2-24.09-25.perf1.tgz   # Expected: a table with app_version 24.09-25.perf1 and status updating
```

Then run the same loop. Expected last line: `24.09-25.perf1 | applied | completed`.

## 11. Test plan for the code round

| ID | Level | Test |
|---|---|---|
| U1 | unit | Job state machine: every row of section 5.2, with the codes 403, 404 and 409 |
| U2 | unit | Request rules of section 4.4: intervals, delivery, mode, criteria |
| U3 | unit | ETag and `If-Match`: 412 on a mismatch, for jobs, subscriptions and configuration |
| U4 | unit | Merge patch (RFC 7396) on a job and a subscription; a null removes an attribute |
| U5 | unit | PSM window: report times, lag, the (start, end] edges, with a fake Prometheus |
| U6 | unit | PSM delivery: callback down, back-off, recovery with at most 6 reports in a tick, backlog limit |
| U7 | unit | Report marks: `no_samples`, `store_unreachable`, `counter_reset`, `job_resumed`, `server_disconnected` |
| U8 | local | Prometheus v3.13.7 with a stamped test target: a sample at the window end is in exactly one report |
| U9 | unit | `[PROMETHEUS]` settings: a missing password file gives `store_unreachable` and FAILED; a change of `pdu_interval` changes the preinstalled job and rows 2 to 4 |
| C1 | contract | Each response body validates against JSON schemas written from v13 3.7.6 and 3.2.6.2.12 to 3.2.6.2.15 |
| C2 | contract | Each route of table 3.7.3-1 answers; each other method returns 405 |
| C3 | contract | The report JSON validates against its own schema, version 1.0 |
| C4 | regression | The 2.0.4 unit tests pass without change. The inventory and alarm routes give the same answers as before. |
| C5 | chart | `helm template` of the patched chart: the `watcher` container has the Secret mount, and every other object equals the render of `012ba01` |
| L1 | live | After the override: FOCOM inventory and alarm paths work, as in the done criteria of R3 ([plan.md](plan.md), section 3) |
| L2 | live | A subscription with a test callback gets one report every 10 s. The samples equal a direct Prometheus query of the same window. |
| L3 | live | The energy of a run window from the report samples equals the Prometheus `increase()` and the `/window` value, to a ratio of 1.000 |
| L4 | live | Callback stopped for 2 minutes: after the restart, all missed windows arrive in order, with no gap and no duplicate sequence |
| L5 | live | After the application update of section 10.8: the pod is ready and L1 passes |

### 11.1 Results of the code round (2026-12-18)

The KVM runs gave all results (verified). The logs are in `~/o2-evidence/pti-o2-performance/`.

| Item | Result |
|---|---|
| U1 to U7, U9 | 44 tests in `tests/unit/test_performance_api.py` (20), `test_performance_psm.py` (19) and `test_performance_contract.py` (5): pass |
| C1 to C3 | In the 44 tests: v13 schemas for jobs, subscriptions, configuration, `api_versions`, dictionaries and problem details; report schema 1.0; 405 for each other method |
| C4 | The 38 upstream unit tests pass without change. Full suite: 82 pass (`full-suite-*.txt`). |
| C5 | helm v3.14.4 (the StarlingX version, sha256 checked): `helm lint` and `helm template` pass with the chart default values. Only three paths differ from the shipped render: the ConfigMap `config.json`, the `watcher` mounts and the pod volumes. |
| Local run (U8, L2 and L4 with fakes) | `tests/local/run_all.sh`: Postgres 9.6, Redis 7.0.5, Prometheus v3.13.7 with basic auth, a stamped fake exporter, a fake receiver. 21 checks pass (`local-run-20261218T121529Z/`). Without the password file: the API answers, both jobs FAILED. With it: both jobs RUNNING, reports valid, samples equal to a direct Prometheus query (7 series), 16 reports in sequence after a 40 s receiver stop, each PDU sample in one report only (32 samples). |
| Image | `bmw.ece.ntust.edu.tw/ravi/pti-o2-performance:473f272`, built from the 2.0.4 Dockerfile. The source files in the image match the commit by md5. |
| Package | `~/oran-o2-24.09-25.perf1.tgz` on the KVM, md5 `87d15ebce926e8d846cc6aac68a9bef2`, 11 files. Built by `stx-app/tools/build_stx_app.sh` behind 9 gates. Three bad inputs (tag `latest`, an added password, a change after the "+" only) each stop the build. |

The local run found two faults that the unit tests missed: a wrong config import and the CA path call of the delivery client. The fork fixes both, and two new unit tests cover them.

### 11.2 Live results (2026-12-18)

Ravi ran section 10 on the live system (verified, Ravi). All times are UTC. The FOCOM answers before and after the update are in `~/o2-evidence/o2ims-l1/` on the KVM.

| Item | Result |
|---|---|
| Fork | `main` of `~/pti-o2-performance` is at `849662d` (`473f272`, `95d661a`, `849662d` on tag 2.0.4). The push to `upstream` is disabled. Since 2026-12-19, the fork is published at https://github.com/ontherays/pti-o2-performance (remote `origin`), with `main` at `528dac3`. |
| Image | Pushed, digest `sha256:4917c6411e4688abb1ca3d63c77f8249716547dda6926bc79ae5a3302c4bf987`. The repository is public. The anonymous manifest check gives 200 from the KVM and from controller-1. |
| Prometheus login | No login 401, `o2ims` 200, `ethos` 200. ETHOS is not affected. The Secret `oran-o2-prometheus` in namespace `oran-o2` has the key `password`. |
| State before the update | Testbed lock free, 0 NF deployments in progress. Tarball md5 `87d15ebce926e8d846cc6aac68a9bef2` on both hosts. Override counts: `o2service` 0, `persistence: false` 0. |
| Application update | 24.09-25 to `24.09-25.perf1`: started 13:25:02, applied 13:27:06 |
| Containers | `postgres` 9.6 and `redis` 7.0.5-alpine3.16 are unchanged. `o2pubsub`, `watcher` and `o2api` run `registry.local:9001/bmw.ece.ntust.edu.tw/ravi/pti-o2-performance:473f272`. The password file is in the `watcher`. |
| L1, FOCOM paths | Health, resource pools, resource types, alarms and alarm records give 200 before and after. Pools and types are the same. Alarms 30 and 30, alarm records 30 and 30. Before the update, health is True and the Deployment Manager check gives `match []`. |
| L1, one 502 | The first alarms call directly after the pod restart gave 502, and the next call gave 200. It occurred once, during the start. It is not a fault. |
| L1, database and settings | The same volume `oran-o2-db-pv` before and after (UID `e8647cf0-135f-415b-b99d-12eb83c31b8e`, Bound, `general`, 10Gi). `o2app.conf` has 6 sections before and 7 after. `[PROMETHEUS]` 0 and 1, `smo_auth_url` 0. |
| L1, subscriptions | No O2ims inventory or alarm subscription before, and none after |
| Performance API | With FOCOM's identity (mTLS and OAuth2, in the FOCOM pod): `api_versions` gives 2.3.0. `preinstalled-cpu-energy` and `preinstalled-server-power` are ACTIVE and RUNNING, the same as in the database. |
| Bundle baseline (TB52) | `/usr/local/share/applications/helm` has only `oran-o2-24.09-25.tgz`. The applied version is `24.09-25.perf1`. |

Report delivery: subscription `6545e1dc-5d2b-48fa-a297-f60bbca77fd2` for `OCloud.ServerEnergy`, with NOTIFICATION, SAMPLE, 10 s and the callback `127.0.0.1:18080` in the `o2api` pod.

| Time | Event |
|---|---|
| 13:35:53 | Subscription created |
| 13:35:50 to 13:36:00 | Window of report 1 |
| 13:36:10 | Report 1 received, 10 s after the end of its window |
| 13:36:20 to 13:37:20 | Reports 2 to 8 received, one every 10 s. The windows of 10 s follow each other with no gap. |
| After 13:37:20 | Subscription deleted (204) |

Each report has the format `ocloud-perf-report/1.0`, with the sequence 1 to 8.

An earlier test subscription (`676cbc49-abd0-4d6b-a08d-60062f0f2883`) received nothing, because its receiver stopped after 90 s, before the first report. With a receiver of 240 s, all reports arrived.

| Live test | State |
|---|---|
| L1, L5 | Pass |
| L2 | The delivery part passes: one report every 10 s. The comparison of the samples with a direct Prometheus query is done in the local run only (section 11.1). The live comparison passed in R4 (section 11.4; recorded in the session report; raw output not kept). |
| L3 | Not run in R3. Passed in R4 at idle (section 11.4; recorded in the session report; raw output not kept). |
| L4 | Not run in R3. The local run covers a receiver stop of 40 s. Passed in R4 (section 11.4; recorded in the session report; raw output not kept). |

### 11.3 Results of the R4 fork build (2026-12-19)

The KVM runs gave all results (verified). The logs are in `~/o2-evidence/pti-o2-performance/`. The live results are in section 11.4.

| Item | Result |
|---|---|
| Commits | `main` of `~/pti-o2-performance`, after `849662d`: `c74f3c5` (code and tests), `528dac3` (chart patch and package) |
| Unit and contract tests | 104 pass, of which 66 are for the performance API (R3: 82 and 44). `flake8` has no finding. File `full-suite-20261219T091215Z.txt`. |
| Local run | `local-run-20261219T090907Z/`: 42 checks pass. The callback uses TLS with a private CA and a token. |
| F1, SMO CA | Without `/configs/smoca.crt`, each try gives `SSLError`, and the receiver gets no request. With it, the reports arrive. |
| F2, token | A callback outside the prefix got no token. With no token file the answer was 401. After the file appeared, sequence 1 arrived with no restart. |
| F3 and Q7, refusals | After a 302 and after a 400, the PSM sent the same sequence again. After the receiver accepted it, the later reports followed in order. The PSM did not follow the redirect. |
| L4 with a fake receiver | Receiver stop of 2 minutes: 34 reports in sequence, no gap and no duplicate |
| F4, log | One line for each stored report. The log holds no token and no callback address. |
| F9, connected state | Not necessary. `OCloud.ServerPduConnected` is in the dictionary since `473f272`, with the metric `ocloud_telemetry_pdu_server_connected` and its own definition ID `fde4ee03-666c-53a2-8060-4e472834b298`. The preinstalled server power job collects it, and the reports of the local run hold it. A server that is not connected for 5 minutes leaves the job, so its reports then have no value 0. |
| Image | `bmw.ece.ntust.edu.tw/ravi/pti-o2-performance:c74f3c5`. The source files in the image match the commit. |
| Package | `~/oran-o2-24.09-25.perf2.tgz` on the KVM, md5 `20f5cf9419ce73857e21891171aa2b5b`, 12 files with `checksum.md5`. Chart `v2.0.4-perf.2+STX.stx`. Built behind 11 gates with helm v3.14.4. |
| New gates | The rendered `watcher` mounts the ConfigMap `oran-o2-smocacrt` at `/configs/smoca.crt` (F1). The rendered Deployment has the required node affinity with `worker-0` and `worker-1` (F8). Three bad inputs (no mount, kepler in the list, a site affinity) each stop the build. |

### 11.4 Live results of R4 (2026-12-19)

Ravi ran section 10.12 and then the rollout of FOCOM 0.3.0 (verified, Ravi). All times are UTC. The FOCOM answers before and after the update are in `~/o2-evidence/o2ims-l1-perf2/` on the KVM.

**O-Cloud side**

| Item | Result |
|---|---|
| Image | `c74f3c5`, digest `sha256:1682ffdff60c8f731e836dc97ec4c37db29b420150bac5d13303456c2abb2fac` |
| Package | `24.09-25.perf2`, md5 `20f5cf9419ce73857e21891171aa2b5b` |
| Override names | Before: `applicationconfig`, `servercrt`, `serverkey`, `smocacrt`. After: the same names and `tokenPrefix`. |
| First update | 11:32:08 to 11:34:12. The pod moved to worker-1, and all checks of step 7 passed. |
| Rollback by mistake | About 11:36 to 11:40: the rollback lines of step 6 ran after the good update, so `perf1` was live again. |
| Second update | 11:41:13 to 11:43:00. `perf2` is live since then. |
| F8, place of the pod | worker-1 |
| L0 from worker-1 | Pass: tcp ok, trust `/configs/smoca.crt`, `/health` 200, `/api/v1/ims` 401 (recorded in the session report; raw output not kept) |
| L1 | Pass: pools, types, 30 alarms and 30 alarm records as before. Same volume (UID `e8647cf0-135f-415b-b99d-12eb83c31b8e`). |
| Preinstalled jobs | Both RUNNING |

**Reports to FOCOM 0.3.0**

FOCOM made the subscription `f7f07521-3102-4a0f-815c-e38abb8978ce` at 13:15:11. The first report arrived at 13:15:30 with HTTP 204. L6 to L8 are defined in the FOCOM receiver design (TD91), section 10.

| Test | Result |
|---|---|
| L2 | Pass: the samples in FOCOM equal a direct Prometheus query in 10 windows of 10 s, with no run active (recorded in the session report; raw output not kept) |
| L3 | Pass on kepler at idle, for three windows: 60 s, 120 s and 300 s. The pass limits were set before the check: 1.000 against Prometheus, 0.999 to 1.001 against `/window`. FOCOM against Prometheus: ratio 1.000000. FOCOM against `/window`: 0.999981 to 1.000174 (recorded in the session report; raw output not kept). |
| L4 | Pass, one stop: after a FOCOM stop of 2 minutes, no report is missing and there is no hole (recorded in the session report; raw output not kept) |
| L6 | Pass: the callback refuses a request without the callback token, and the callback token opens no other route (recorded in the session report; raw output not kept) |
| L7 | Pass, one restart: after a restart of the `o2api` pod, no report is missing and there is no hole (recorded in the session report; raw output not kept) |
| L8 | Open: the size of the FOCOM store after 24 h |
| L2 and L3 at a PDU interval of 1 s | Pass on 2026-12-20: 40 samples in each 10 s step, FOCOM against Prometheus 1.000000, against `/window` 0.999997 to 1.000003 ([pdu-collector.md](../3-operations/pdu-collector.md), section 6.2) |

| Open item | Settlement |
|---|---|
| Path from worker-0 to FOCOM | L0 when the pod runs on worker-0 |
| L3 with the window of a live ETHOS run | Done on 2026-12-19 with one run: section 11.5 |

### 11.5 Consumer side (2026-12-19)

Every part of the path is in use. ETHOS (since `9b257ee`, now `7be0a69`) reads the CPU and server energy of a run from FOCOM first, then from Prometheus, then from `/window`. A level uses a source only when that source is usable for every window of the run. The receiver, its store and its window route are in the FOCOM receiver design (`o2-focom-nfo`, `docs/1-overview/focom-performance-design.md`).

Evidence: one production run, job `j-20261219T151558Z`, run `20261219T1517Z-oai-cudu_swphy_pega_samsung_o5gs_kepler-DL1200M-023` (verified, live). The load was DL UDP at 1200 Mbit/s for 60 s, on kepler with the OAI CU and DU split and RU-B. The evidence is in `~/o2-evidence/2026-12-19-ethos-focom-production-run/`.

| Item | Result |
|---|---|
| Source | FOCOM for the CPU and the server level in the baseline and the traffic window, coverage 1.0 |
| FOCOM against Prometheus | 1.000000 to 1.000011 |
| FOCOM against `/window` | 0.999677 to 1.000015 |
| Reason for 1.000011 | ETHOS maps each window to the clock of the source. In the traffic window, the measured offset was +9 ms for FOCOM and -2 ms for Prometheus. With the same offset, the mean power values are equal. |
| Repeat of the FOCOM query | Equal to the run record |
| Reports | Subscription `f7f07521-3102-4a0f-815c-e38abb8978ce`. Baseline: sequence 732 to 739. Traffic: 736 to 745. |
| Later report | At a later read, the traffic window also named report 746. It held only samples after the window end, so the energy did not change. |
| Delay | FOCOM had the complete traffic window 22.4 s after its end. ETHOS left the traffic step about 23 s after the traffic end, against about 5 s in the earlier run below, which did not read FOCOM. |
| DRAM energy | From Prometheus, with its own source label. No EE KPI uses it. |
| Wait limit of ETHOS for FOCOM | 40 s, live since 2026-12-19 (ETHOS `5b2a4cb`). This run used `9b257ee` with 30 s. The pilot below used 40 s. |

Ten more idle windows of 60 s used the ETHOS read functions on 2026-12-19, five on each node (verified, `~/o2-evidence/2026-12-19-ethos-focom-energy-source/windows.txt`). FOCOM against Prometheus was 1.000000 in all of them. Against `/window`, kepler gave 0.999953 to 1.000033 for the CPU and the server. joule gave 0.999950 to 1.000031 for the CPU.

**Wait for FOCOM in 25 runs.** The job is `j-20261219T161712Z` (2026-12-19, 16:17 to 17:35 UTC). It ran C1 (OAI CU and OAI DU, `oai-cudu`) on kepler with RU-B. It had 5 deployments, 5 DL loads and 25 runs, with no failure. FOCOM was the source of the CPU and server energy in all 50 windows, with 0 fallbacks. The evidence is in `~/o2-evidence/2026-12-20-c1-repeat-pilot/`.

| Item | Result |
|---|---|
| Complete after the traffic end, seen by the watch script | 13.2 to 23.3 s, median 22.2 s (n = 25) |
| Result line of ETHOS after the traffic end | 11.6 to 23.5 s (n = 25) |
| FOCOM against Prometheus | 0.999989 to 1.000009 (n = 150: 50 windows, 2 packages and the server) |
| FOCOM against `/window` | 0.999402 to 1.000397 (n = 150, same values) |

All times are inside the limit of 40 s. They are also below 30 s, so the pilot does not show that 40 s is necessary. The PDU polling was 5 s.

**Limits of this evidence.** FOCOM and Prometheus hold the same samples, so their ratio shows a transport without loss, not meter accuracy. The `/window` values come from the same RAPL counters and PDU readings. The live run covers one load, one pairing and one node. The pilot covers five loads, the same pairing and the same node.

**Comparison with one earlier run.** The run of job `j-20261218T091910Z` had the same job plan. Chart commit `f879f49` then changed the TDD pattern (DDDSU to DDDDDDDSUU) and the CU image. The loss was 14.78 % in the earlier run and 0.21 % in the production run.

| Production run minus the earlier run | Baseline (W) | Traffic (W) |
|---|---|---|
| Server | +1.484 | +1.863 |
| RU-B | -0.504 | -0.089 |
| Site | +0.980 | +1.774 |

These are the differences between two runs with different settings. They show no tolerance and no run-to-run variation.

## 12. Answers to the open questions

### 12.1 Answers

Ravi answered on 2026-12-18. Two checks came first, read only:

- Q1: v13 3.1.2 puts the major version of the API in the path, and v13 3.7.2 sets it to 2 for 2.3.0 (V, section 4.1).
- Q9: the chart puts `applicationconfig` in a ConfigMap (V, chart `012ba01`, `templates/application_config.yaml:17,27`). So the ConfigMap branch of the Q9 answer applies.

| ID | Question | Answer | Sections changed |
|---|---|---|---|
| Q1 | API name in the path | `/o2ims-infrastructurePerformance/v2`. `api_versions` reports 2.3.0. The hyphen form is deviation D1. | 4.1, 4.2 |
| Q2 | Number of preinstalled jobs | Two: CPU energy at 1 s, server power at the PDU poll interval (1 s since 2026-12-20, 5 s before) | 4.4, 5.3, 8.2 |
| Q3 | `subscriptionMode` ON_CHANGE | Accepted and served as SAMPLE at 10 s: deviation D2 | 4.4 |
| Q4 | Backlog limit when FOCOM is down | 24 h, configurable. The PSM keeps only the last sent time of each subscription and builds missed reports again from Prometheus. | 6.4 |
| Q5 | Check of the callback at subscription create | Only the URL form, no test POST | 4.4 |
| Q6 | `retentionPeriod` writes | Only 365 is accepted. Another value returns 400 with the reason: the retention is set in the Prometheus chart. | 5.1 |
| Q7 | Alarm for a FAILED or DEGRADED job | Job status only, no alarm: deviation D3 | 6.4 |
| Q8 | The file `pm-dictionary/ocloud-du-pm-dictionary.json` | Kept until the fork dictionary is live | 8.3 |
| Q9 | Delivery of the Prometheus password to the PSM | A Kubernetes Secret mounted as a file. `o2app.conf` holds only the file path. This needs a chart change. | 2.2, 2.3, 6.3, 10.3 |
| Q10 | Resource of the CPU package energy | The `pserver` resource, with the socket as a label | 8.2 |
| Q11 | Authentication of the callback | As the 2.0.4 notifications: SMO CA and the `[PUBSUB]` OAuth2 settings. Two facts change this for FOCOM (2026-12-19): the `watcher` container had no SMO CA (TB59, fixed by F1), and FOCOM uses a callback token (D8). | 2.3, 6.4 |
| Q12 | Place of the fork | A new repository `~/pti-o2-performance` from tag `2.0.4` (`6748085`). It keeps the upstream `LICENSE`. Tag `2.0.4` has no NOTICE file. | 2.3 |
| Q13 | Process of the PSM | A second service in the `watcher` process. Q9 needs a chart change, so the chart changes in one place: a Secret volume and its mount in the `watcher` container. No new container. | 2.3, 10.3 |
| Units | Unit of the report samples | Joules (and watts) as stored. The dictionary gives the standard unit of `PEE.Energy` (kWh, TS 28.552 5.1.1.19.3) and the factor 3 600 000 (TS 28.554 6.7.3.4.2 note 1). | 8.2 |

The code round answers Q14 (V, 2026-12-18): the shipped package `oran-o2-24.09-25.tgz` (md5 `86f03eb0cc04c4d7d6ffefc4cddcbafb`, the copy on controller-1) is the base. The repack is in section 12.3.

### 12.2 Deviations from v13 and GA&P

| ID | Clause | Deviation | Reason |
|---|---|---|---|
| D1 | v13 3.7.3 (`O2ims_infrastructurePerformance`) | The path uses `o2ims-infrastructurePerformance` | Consistency with the deployed `pti-o2` inventory and monitoring paths that FOCOM uses (Q1) |
| D2 | v13 3.7.6.2.8 (`subscriptionMode`) | ON_CHANGE is served as SAMPLE at the report interval | A counter changes at each sample, so ON_CHANGE gives the same data as SAMPLE (Q3) |
| D3 | v13 2.1.7.2.6, third exception case | A failed or degraded job raises no alarm. Only the job status shows it. | The 2.0.4 alarm path reads StarlingX FM alarms. An own alarm source is a larger change (Q7). |
| D4 | v13 3.7.6.2.5 (`reportDeliveryMechanism`) | FILE and STREAM return 400 | NOTIFICATION covers the FOCOM need (decision 2 of TD10) |
| D5 | v13 3.7.6.2.4 note 1 (`retentionPeriod`) | Only 365 days is accepted. The note allows a minimum, not a fixed value. | The API never claims a retention that Prometheus does not have (Q6) |
| D6 | StarlingX application metadata | `upgrades.auto_update: false` and `downgrades.auto_downgrade: "false"` in the fork package | StarlingX must not replace the fork on a platform update. See the limit in section 12.3. |
| D7 | v13 3.2.2, 3.2.4.15.2 and 3.2.4.16.2 (dictionary routes) | The dictionary routes are below `/o2ims-infrastructureInventory/v1`. v13 sets the major version 2 and the name `O2ims_infrastructureInventory`. | The base `pti-o2` 2.0.4 serves the inventory there, and FOCOM uses that path. A new path breaks FOCOM (TB58). |
| D8 | v13 3.1.7 (security of notifications) | The report callback uses TLS with a verified server certificate and a static bearer token. v13 asks for mutual TLS and OAuth 2.0. | Keycloak has no HTTPS, and mutual TLS needs a second FOCOM listener. Move to OAuth 2.0 after Keycloak has HTTPS (TD91, Q1). |

The Q7 answer named GA&P for the alarm expectation. That text is in v13 2.1.7.2.6. GA&P 3.9 has no such statement (V, the text of GA&P 3.9 read on 2026-12-18).

The comparison with v13 on 2026-12-19 found three more differences. TB58 is now D7. The fork corrects TB56 and TB57 from `c74f3c5` ([tracker.md](../tracker.md)). The deployed `perf2` has both corrections, tested offline. The status of each route is in [standards.md](standards.md), section 3.

### 12.3 Decisions of the code round

The code round made these decisions from the design (V, in the commits named).

| Topic | Decision | Evidence |
|---|---|---|
| Chart version | `v2.0.4-perf.1+STX.stx`. Helm ignores the part after "+" when it matches versions, so the change is before it. A pre-release part cannot collide with a later upstream `v2.0.5`. | An index with both charts: `--version v2.0.4+STX.stx` and `--version v2.0.4-perf.1+STX.stx` each give their own chart; no `--version` gives the shipped one (helm v3.14.4) |
| Application version | `24.09-25.perf1`. `application-update` refuses only the applied version (sysinv `api/controllers/v1/kube_app.py:507`). A new string cannot reuse the inactive record of a later StarlingX build (`:517-522`). `LooseVersion` puts it after 24.09-25 and before 24.09-26, with no compare of a number to a text. | sysinv `r/stx.10.0` `08730f8` |
| Downgrade | sysinv moves an installed version that no bundle offers back to the newest lower bundle, unless the installed metadata sets `downgrades.auto_downgrade` false (`conductor/manager.py:8028`, `:8101-8106`). The value is the text `"false"`, because `distutils` `strtobool` fails on a YAML boolean. | sysinv `common/app_metadata.py:442-447`, `common/utils.py:419-422` |
| Limit of D6 | sysinv reads `auto_update` from the bundle table, not from the installed package (`conductor/manager.py:8089`). A later StarlingX bundle of `oran-o2` with a higher version replaces the fork. Check the bundles before each platform patch. | sysinv `objects/kube_app_bundle.py:24` |
| Plugin wheel | Unchanged. It uses the names `oran-o2` (application, chart and namespace) and no version. | `k8sapp_oran_o2/common/constants.py`, `helm/oran_o2.py` of the wheel |
| `[PROMETHEUS]` section | The chart adds it to `config.json` when the site `applicationconfig` has none. A site section is kept as it is. | Render with a site config that has the section |
| Chart patch | Kept as `stx-app/tools/oran-o2-chart.patch` and applied at build time. The shipped chart holds a hard-coded database password, so no new file copies it. | `stx-app/tools/build_stx_app.sh` |
| ETag | Computed from the representation (SHA-256), not stored | `o2ims/performance/service.py` |
| Preinstalled jobs | `PATCH`, `DELETE`, suspend and resume give 403. `PATCH` of a DEPRECATED job gives 409. | `test_performance_api.py` |
| Measured resources and collected measurements | v13 does not define these types. The fork gives `{resourceId, resourceTypeId, addedTime, removedTime}` and `{performanceMeasurementDefinitionId, addedTime, removedTime}`. | `o2ims/performance/service.py` |
| `performanceDictionaryId` of a resource type | Not added to the 2.0.4 inventory route (0..1 in v13), so the existing routes stay unchanged | `o2ims/views/__init__.py` |
| First report window | The 10 s window that contains the subscription time, so report 1 can cover up to 10 s before it (live: created 13:35:53, first window 13:35:50 to 13:36:00). | `first_cursor` in `o2ims/performance/service.py` |
| Server presence | A server with no Prometheus series for 5 minutes leaves the measured resources. If Prometheus does not answer, the inventory scope stays. | Local run 2: no series gave FAILED and no resources |

## 13. References

- O-RAN.WG6.TS.O2IMS-INTERFACE-R005-v13.00: 2.1.7 (performance service operations), 3.1.2, 3.1.5, 3.1.7, 3.1.8, 3.2.4.15, 3.2.4.16, 3.2.6.2.2, 3.2.6.2.12 to 3.2.6.2.15, 3.7.
- O-RAN.WG6.TS.O2-GA&P-R005-v12.00: 3.9 (3.9.5 PM job, 3.9.6 source of truth, 3.9.8 dictionary, 3.9.9 example, 3.9.11 retention), 3.11 (energy management).
- 3GPP TS 28.552 V20.4.0 (2026-09), 5.1.1.19. TS 28.310 V20.1.0 (2026-09), 4.1, 6.3. TS 28.554 V20.3.0 (2026-09), 6.7.3. TS 32.404, 3.3 (template). Copies: `~/research/3gpp/`.
- `pti-o2`: tag `2.0.4` (`6748085`), chart `012ba01`; the fork `~/pti-o2-performance`, `main`, commits `473f272` to `528dac3`; later performance code at master `afc3042` (`o2ims/views/performance_*.py`), for comparison only. StarlingX app-oran-o2 branch `r/stx.10.0`. StarlingX `config` (sysinv) branch `r/stx.10.0` at `08730f8`, in `~/research/stx-config`.
- This repository: decisions TD10, TD12, TD88, TD89, TD90 in [design.md](design.md); [standards.md](standards.md), section 2; [prometheus-app.md](../3-operations/prometheus-app.md), sections 9 to 11; [metrics-catalog.md](../2-interfaces/metrics-catalog.md), section 9; [pdu-collector-api.md](../2-interfaces/pdu-collector-api.md), section 3.
