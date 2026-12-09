# Resilience and offline data

## D1: duplicate submissions

1. Give every client-created operation a UUID idempotency key, stable across retries. Send it in an `Idempotency-Key` header with actor, facility, operation type, schema version, and payload hash. The server stores the key, authenticated scope, hash, status, and resulting resource ID in the same transaction as the visit/contact/patient mutation. Repeating the same key and hash returns the original outcome; reusing a key with a different hash returns 409. Unique facility-scoped patient numbers and client-generated patient UUIDs prevent a repeated create from making another patient. Writes that cannot be safely merged return a conflict, not a duplicate.
2. The client persists the operation ID and exact payload in its encrypted durable queue before showing “saved locally.” Retries preserve both. It removes an item only after an acknowledgement; after timeout it retries that same operation, never reconstructs a new ID. Queue order is retained for dependent operations.
3. Retain keys at least as long as the maximum supported offline period plus operational recovery margin; choose 90 days, backed by durable archive/partitioning. After expiry, old client versions are blocked from blind replay and must reconcile against server state or a supervised import. Do not silently treat an expired key as new.
4. Stop duplicate generation first. Identify likely duplicates using facility, stable identifiers, demographics, source IDs, and visit timestamps; do not automatically delete or merge ambiguous clinical records. A trained records steward reviews a candidate set with provenance and audit trail. Use a reversible merge that preserves both source IDs and all visits, contacts, and references, records who approved it, and supports rollback. Correct duplicate visit entries similarly with clinical governance; retain tombstones and reason codes.

## D2: outage conflicts and shared devices

### Question 3: offline edit conflicts

Each record has a server version and each queued edit records the version it was based on. On Wednesday, the API detects that the Monday edit used an older version than Tuesday’s central change and returns a conflict containing both versions and field-level differences.
The clinician sees a clear “changed elsewhere” screen with the last sync time; neither version disappears nor do they get automatically overwritten.
A clinician or designated records steward compares the clinical meaning and chooses the resolved values, with the decision and both source versions audited. For safety-critical fields, require an authorized clinician to resolve. The application team defines conflict mechanics; clinical data governance decides the policy.

### Question 4: sensitive local data

Encrypt the device database and queue with OS-backed keys, bind keys to managed device identity, lock after short inactivity, require individual sign-in, limit cached patients to the assigned facility and needed fields, and remove local keys on device retirement or reported loss. Use full-disk encryption, remote wipe where available, session timeout, and audit of offline access.
Do not store passwords, identity-provider refresh tokens, unrestricted national/district datasets, or patient data in browser local storage, logs, analytics, crash reports, or unencrypted exports. On unmanaged shared computers, refuse offline patient data entirely; allow only a safe sign-in/error shell until a managed encrypted facility device is available.
