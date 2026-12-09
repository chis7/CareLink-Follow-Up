
## mermaid
flowchart LR
    subgraph Facility["Facility"]
        C[Clinic browser / PWA]
        F[Facility PostgreSQL<br/>Local API · durable outbox<br/>Encrypted disk · UPS<br/>For 1,100 intermittent/offline sites]
        C <-->|Facility LAN API| F
    end

    subgraph National["In-country national platform"]
        N[National API<br/>Authentication · validation · idempotency]
        A[CareLink modular monolith<br/>Follow-up · identity · audit<br/>Lab consumer · reporting outbox]
        P[(National PostgreSQL<br/>Authoritative transactional data)]
        R[Read replica<br/>Approved reporting views]
        W[Reporting extract worker<br/>Outbox checkpoints · schema validation]
        M[National reporting platform]
        K[(Kafka topic<br/>lab-results.v1)]
        O[Observability<br/>Metrics · logs · traces · correlation IDs]

        N -->|Validated requests| A
        A <-->|Read/write| P
        P -->|Replication| R
        R -->|Approved aggregates| W
        A -->|Outbox events and checkpoints| W
        W -->|Versioned HTTPS extracts| M
        K -->|Idempotent consumer| A
        A --> O
    end

    C -->|HTTPS directly for 400 reliable sites| N
    F <-->|mTLS sync batches · idempotency keys| N

    L[Laboratory system] -->|FHIR / HL7| X[Lab integration adapter<br/>Validate · deduplicate · publish]
    X -->|Validated, versioned events| K

    classDef clinic fill:#e8f2fc,stroke:#5a91c1,color:#18344b
    classDef facility fill:#e9f7f2,stroke:#4c9b83,color:#18344b
    classDef national fill:#eaf0fb,stroke:#698ac1,color:#18344b
    classDef data fill:#fff4df,stroke:#cc9941,color:#18344b
    classDef external fill:#f2edf8,stroke:#9274b2,color:#18344b
    classDef ops fill:#edf1f4,stroke:#718697,color:#18344b

    class C clinic
    class F facility
    class N,A national
    class P,R,K data
    class L,X,W,M external
    class O ops
```

## 1. Major components and communication

Follow-Up is a Ministry-owned CareLink EHR module reusing patient identity and navigation. The Ministry owns product decisions; its technical partner supports operations. Browsers access APIs, never databases. The 400 reliable sites call the national API via HTTPS; 1,100 others use a local API/PostgreSQL node, syncing over mTLS when connected.

The national API is a modular monolith (follow-up, patient, identity, sync, integration) on national PostgreSQL. Load-test its stateless tier and connection pools for 3,000 concurrent weekday users. Reusing CareLink services and limiting scope fits nine engineers and nine months.

## 2. Facility and national data; reconciliation

At 400 stable sites, the national API writes to national PostgreSQL, the system of record. Remaining sites store assigned patients, visits, follow-up state, and a sync outbox in facility PostgreSQL. Confirm saves after local commit. Operation IDs, acknowledgements, versions, and idempotent replay prevent duplicates; authorized staff review conflicts, never silent last-write-wins. Transfers preserve national patient ID, visit origin, and assignment history; receiving-site acceptance and national acknowledgement update follow-up responsibility.

Facility nodes use UPS power, mirrored storage, encrypted backups, and WAL recovery. Critical sites add synchronous standby; others restore backups and replay the outbox. Pilot restore drills.

## 3. API and external integrations

Both paths use a versioned API with server-side scope checks. An in-country adapter validates FHIR/REST lab events, deduplicates by source ID, and publishes to Kafka. CareLink consumes at least once, processes idempotently, and commits offsets after the PostgreSQL transaction. Invalid/exhausted events enter a restricted dead-letter topic for review and replay. Encrypt Kafka in transit/at rest; restrict access/retention; monitor lag and dead-letter age. A reporting worker validates approved read-replica aggregates and sends versioned HTTPS extracts; the platform has no database credentials.

## 4. Authentication and authorisation

Use Ministry OIDC, MFA for privileged roles, short-lived tokens, and facility/district claims. Clinicians read and write within their facility; facility administrators manage local users/configuration; district officers read their district; national users have audited national access. Every API enforces scope. Offline facilities use provisioned, expiring device credentials and cached roles for previously provisioned data; privileged administration and cross-facility queries need connectivity.

## 5. Client behavior during multi-day outages

During multi-day internet outages, browsers use the local API and PostgreSQL over the LAN. The server queues sync, displays last national sync and stale-data status, retries with backoff, and exposes conflicts. Workstation failure leaves committed records intact. Facility-node failure requires standby or restore; never label an uncommitted write saved. For older 4 GB computers/browsers, use keyboard-first semantic screens, small responses, and 50–100-row pages for lists over 10,000.

## 6. Health monitoring in clinic terms

Track list-opening time, saved contacts, facility availability, time since national sync, lab delay, queued visits, failed batches, stale-list age, backup health, and successful sessions. Alert when clinics cannot save or sync. Logs carry correlation IDs and operation metadata only, never patient details, notes, tokens, or payloads.

## 7. Deployment and data residency

Host the national API, Kafka, PostgreSQL, and backups in Ministry-approved in-country infrastructure. Deploy managed PostgreSQL/API appliances to the 1,100 unreliable-link sites; stable sites use the national API directly. Fleet tooling, patching, power, backups, and restore support add cost. Since clinics stay open during releases, use rolling backward-compatible migrations, feature flags, cohort pilots, health checks, and rehearsed rollback. Use invented assessment data only.

## 8. Three largest technical risks

1. **Delayed/duplicate lab or sync events:** idempotent event IDs, offset-after-commit, lag/dead-letter alerts, version checks, and outage drills.
2. **Sensitive data on servers/shared devices:** least privilege, encryption, short sessions, audit, and penetration tests.
3. **1,100-site rollout/support:** managed fleet tools, representative pilots, clinic-facing monitoring, staged rollout, and tested recovery.

## Trade-offs

- **Facility PostgreSQL at 1,100 unreliable-link sites vs workstation databases:** LAN service and workstation-failure protection, at the cost of server management and backups.
- **Direct national API at 400 reliable sites vs a server at every clinic:** avoids unneeded local infrastructure but depends on national API availability/capacity.
- **Kafka vs synchronous lab calls:** buffers outages and allows replay but adds broker, schema, and lag-monitoring work.
- **Modular monolith vs microservices:** simpler for this team; split modules if scale or ownership later justifies it.
- **PostgreSQL and assigned data vs document storage/full replication:** clearer constraints and privacy, but sync and migrations need discipline.
