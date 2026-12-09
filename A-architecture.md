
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

CareLink Follow-Up is a module in the Ministry-owned CareLink EHR; it reuses patient identity and navigation. The Ministry owns product decisions and the technical partner supports delivery and operations. Workstations are thin web clients: they never connect directly to a database. The 400 reliably connected facilities call the national API over HTTPS. The 800 intermittent and 300 often-offline facilities call a local facility API over the LAN; each local API uses its on-prem PostgreSQL server and synchronizes upstream over mutually authenticated TLS when the internet is available.

The national API is a modular monolith with follow-up, patient, identity, sync, and integration modules backed by national PostgreSQL. Size and load-test its stateless API tier and connection pools for about 3,000 concurrent weekday users. The first release fits two senior, five software, and two junior engineers over nine months by reusing CareLink services and limiting scope.

## 2. Facility and national data; reconciliation

For the 400 stable sites, data is written through the national API to national PostgreSQL. For the other 1,100, each facility PostgreSQL stores only its assigned patient subset, local visits, follow-up state, and an outbox of unsynchronized operations. National PostgreSQL is the national system of record. Local writes commit before the UI says “saved”; stable operation IDs, acknowledgements, versions, and idempotent replay prevent duplicate writes. Conflicts go to authorized review, never silent last-write-wins. Facility transfers retain a stable national patient ID, visit origin, and versioned assignment history; the receiving facility accepts the transfer and national acknowledgement changes follow-up responsibility.

Facility servers use UPS power, mirrored storage, encrypted backups to a separate local device, and WAL recovery. Sites requiring continued service through a server-node failure need a synchronous standby; backup restore and outbox replay remain the recovery path elsewhere. Test restores at pilots.

## 3. API and external integrations

Both paths share a versioned API with server-side scope checks. An in-country adapter accepts FHIR/REST, validates and deduplicates by source event ID, then publishes to Kafka. CareLink consumes at least once, processes idempotently, and commits offsets after the PostgreSQL transaction. Invalid/exhausted events go to a restricted dead-letter topic for review and replay. Encrypt Kafka storage and traffic, restrict ACLs/retention, and monitor lag/DLQ age. The reporting worker reads approved replica aggregates, validates them, and sends versioned HTTPS extracts; the platform has no database credentials.

## 4. Authentication and authorisation

Use Ministry OIDC, MFA for privileged roles, short-lived tokens, and facility/district claims. Clinicians read/write at their facility; facility administrators manage local users/configuration; district officers read their district; national users have audited national scope. Every API checks the user’s scope. Offline facilities use locally provisioned, expiring device credentials and cached role scope for previously provisioned facility data; privileged administration and cross-facility queries require connectivity.

## 5. Client behavior during multi-day outages

At intermittent/offline sites, the browser continues to use the local API and PostgreSQL over the LAN while internet access is down. The facility server queues upstream sync, shows last national sync time and stale-data status, retries with backoff, and exposes conflicts. A workstation crash does not remove the facility’s saved record. If the facility server fails, its standby or restore procedure is required; the UI must never claim an uncommitted write was saved. For 6–10-year-old 4 GB computers and older browsers, use keyboard-first semantic screens, small responses, and 50–100-row pages for lists over 10,000 patients.

## 6. Health monitoring in clinic terms

Monitor time to open a list, contact attempts saved, local facility-server availability, minutes since national sync, lab-result delay, queued visits, failed batches, stale-list age, backup/standby health, and successful clinic sessions. Alert when a clinic cannot save or sync. Logs include correlation IDs and operation metadata, never patient names, phone numbers, notes, tokens, or request bodies.

## 7. Deployment and data residency

Host the national API, Kafka, PostgreSQL, and backups in Ministry-approved in-country infrastructure. Deploy a standard managed PostgreSQL/API appliance to the 1,100 intermittent/offline sites; the 400 stable sites need no facility database and use the national API directly. Fleet management, patching, power protection, backups, and restore support are significant costs. Clinics stay open during releases, so use rolling, backward-compatible migrations, feature flags, cohort pilots, health checks, and rollback rehearsals. Use invented data only in the assessment.

## 8. Three largest technical risks

1. **Delayed or duplicate lab/sync events:** idempotent event IDs, offset-after-commit, lag/DLQ alerts, version checks, and outage drills.
2. **Sensitive data on local servers/shared devices:** least privilege, encryption, short sessions, audit, and penetration testing.
3. **1,100-site server rollout and support:** managed fleet tooling, representative pilots, clinic-facing monitoring, staged rollout, and tested recovery.

## Trade-offs

- **Local PostgreSQL for 1,100 unreliable-link sites over independent workstation databases:** shields saved records from workstation disk failure and supports LAN operation during internet outages; requires managed servers, backups, and support.
- **Direct national API for 400 reliable sites over a facility server at every clinic:** avoids unnecessary local infrastructure where connectivity is dependable; requires national API capacity and availability.
- **Kafka for lab events over synchronous direct calls:** buffers delivery through outages and supports replay; adds broker operations, schema governance, and consumer-lag monitoring.
- **Modular monolith over microservices:** smaller operational burden for the available team; extract modules if scale or ownership later requires it.
- **Relational PostgreSQL and bounded facility data over document storage or full national replication:** constraints and privacy are clearer; migrations and sync need discipline.
