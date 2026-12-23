# Architecture and workflow

## System block diagram

```mermaid
flowchart TD
    U["Browser"] --> UI["React and Tailwind"]
    UI -->|Form or request| API["FastAPI and role checks"]
    API -->|Validated inputs| S["Hashing and custody services"]
    S -->|Metadata and events| DB["PostgreSQL"]
    S -->|Ciphertext and tag| V["Encrypted vault"]
    DB -->|History and hashes| R["Verification and reporting"]
    V -->|Encrypted bytes| R
    R -->|Result or export| API
    API -->|JSON, PDF or working copy| UI
```

React gathers the case, acquisition details and selected file. The backend checks the account, role and request. SQLAlchemy persists the record and event sequence. The storage service writes an encrypted file under a generated identifier. The response supplies the record ID, original digests and custody events.

## Evidence workflow

```mermaid
flowchart TD
    A["Collect an authorized copy"] --> B["Compute SHA-256 and SHA-512"]
    B --> C["Encrypt and register acquisition"]
    C --> D["Record custody events"]
    D --> E{"Verification mode"}
    E -->|Stored| F["Check GCM tag and rehash"]
    E -->|Candidate| G["Hash the proposed copy"]
    F --> H{"Authenticated and matching?"}
    G --> I{"Both digests match?"}
    H -->|Yes| J["Record match"]
    H -->|No| K["Record failure"]
    I -->|Yes| J
    I -->|No| K
    K --> L["Timeline and audit report"]
    J --> L
```

| Stage | Example input | Observable result |
| --- | --- | --- |
| Acquisition | original.txt, 42 bytes, device WS-07, Lab 04 | An evidence code, collector, timestamps and Pending status |
| Hashing and encryption | Original bytes plus a server-side key, fresh 12-byte nonce and evidence ID as associated data | Two digests and an encrypted file with an authentication tag |
| Custody | Recipient, reason, tool or findings | Numbered events with actor, role, timestamp and hash snapshot |
| Stored check | Evidence ID | Authenticated digest match or a failure result |
| Candidate comparison | changed.txt, 42 bytes, device WS-08 | Mismatch in both digests, with no write to the original |
| Reporting | Case or evidence ID and PDF or JSON | Fresh integrity and chain results, plus an export record |

## Code walk

1. `frontend/src/pages/EvidenceRegisterPage.jsx` collects a multipart form. `backend/routers/evidence.py` validates it and associates the authenticated collector.
2. `backend/services/hashing.py` and `crypto_storage.py` compute the digests and encrypt the file. AES-GCM needs no block padding. A random 32-byte server key comes from private configuration.
3. `backend/services/custody.py` appends the next event and updates the custodian on transfer or release. A stored check authenticates before hashing. A candidate comparison runs against the submitted bytes.
4. `backend/services/audit_chain.py` links selected actions with the previous entry hash and authenticates each new hash using a distinct HMAC key. PostgreSQL serializes head updates. The verifier reports the earliest broken entry and marks the following portion untrusted.
5. `backend/services/reports.py` builds a structured snapshot and hashes its canonical content. PDF and JSON are independent exports with their own report IDs and timestamps.

