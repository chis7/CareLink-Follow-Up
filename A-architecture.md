# CareLink Follow-Up architecture

```mermaid
flowchart LR
 C[Clinic browser / PWA] <-->|HTTPS APIs; local encrypted queue| F[Facility gateway and encrypted SQLite cache]
 F <-->|mTLS sync batches; idempotency keys| N[In-country national API]
 N --> A[Modular monolith: follow-up, identity, audit]
 A --> P[(National PostgreSQL primary)]
 P --> R[Read replica / reporting extracts]
 L[Laboratory system] -->|versioned FHIR/REST adapter| A
 A -->|outbox; validated aggregates| M[National reporting platform]
 A --> O[Metrics, logs, traces; no patient payloads]
```

Deploy a modular monolith initially: follow-up, patient, identity, sync, and integration modules share a versioned API and relational store but own clear boundaries. The browser calls JSON over HTTPS; the facility gateway mediates local writes and signed, batched replication over mutually authenticated TLS. PostgreSQL is authoritative nationally; the facility retains only its assigned patients, current follow-up state, and unsent events. A transactional outbox sends immutable, uniquely identified events. The national side acknowledges event ids and versions. Facility-local IDs are stable UUIDs; conflicts are explicit records, never silent last-write-wins. District/national reporting uses read-only aggregates and an outbox consumer, not direct database access.

The lab adapter accepts a documented, versioned interface (FHIR where supported, otherwise a narrow REST contract), validates and deduplicates messages, and quarantines malformed events. Reporting receives versioned aggregate exports with schema negotiation and replay. Both integrations have separate credentials, allowlists, monitoring, and dead-letter handling.

Use the Ministry identity provider with OIDC, MFA for privileged roles, short-lived access tokens, and facility/district claims. Clinicians read/write within one facility; facility administrators manage users/configuration only at their facility; district officers read their district; national users receive explicitly audited national scope. The API enforces scope on every request and every referenced object. Offline clinics use a locally provisioned, expiring device credential and role cache; clinicians can use only previously provisioned facility data, with sensitive writes queued and marked pending. Privileged administration and cross-facility queries require connectivity.

For outages of hours or days, the PWA shows the last successful sync time and clearly labels stale data. It permits bounded local patient lookup and visit capture, encrypts an append-only queue, retries with backoff, and offers a visible sync status and conflict worklist. Do not imply that national data is current. Device loss triggers credential revocation and key rotation.

Monitor user-facing measures: time to open a patient list, proportion of contact attempts saved, minutes since facility sync, queued visits awaiting upload, failed/rejected sync batches, stale-list age, and successful clinic sessions. Alert on a clinic being unable to save or synchronize, not only server CPU. Logs carry correlation IDs and actor/operation metadata but exclude names, phone numbers, notes, tokens, and request bodies.

Deploy in Ministry-controlled in-country infrastructure, with encrypted backups replicated to a second approved in-country site. Use rolling releases, expand/contract database migrations, health checks, feature flags, and rollback rehearsals during clinic hours; keep old API versions readable through a compatibility window. A small team can deliver this within nine months by keeping the first release as a modular monolith and limiting adapters to agreed contracts.

Trade-offs: (1) modular monolith over microservices: simpler operations and transactions for a small team; accept later extraction if scale or ownership demands it. (2) facility gateway with queued event sync over a cloud-only web app: works during multi-day outages; costs local support and conflict-resolution work. (3) PostgreSQL relational records plus outbox over a document store: constraints and reporting are clearer; accept deliberate schema migrations. (4) encrypted bounded offline data over full local replication: reduces exposure on shared devices; some workflows remain unavailable offline.

Largest risks: synchronization conflicts or duplicates, mitigated by stable event IDs, idempotent endpoints, version checks, and outage drills; unauthorized exposure on shared endpoints, mitigated by least privilege, encryption, short sessions, audit, and penetration testing; disruptive rollout across 1,500 mixed facilities, mitigated by representative pilots, telemetry, rollback, and staged cohorts.
