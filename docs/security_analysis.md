# Scope and operating limits

EvidenceChain is a single-workspace teaching application. Use controlled, synthetic evidence only. New workspaces assign the setup password only to admin. Other sample identities have independent random passwords that are discarded at setup. Assign individual credentials before using those accounts. Public registration and the original destructive demonstration endpoints default to disabled. Keep them disabled. The demonstration in the interface compares two harmless text files.

## What the checks establish

- A successful stored check means that the encrypted bytes authenticated with the configured key and evidence ID, and both computed digests matched the references at check time. A missing file or authentication failure is recorded as GCM_AUTH_FAILED and blocks the working copy. Investigate storage and key configuration before concluding that someone altered a file.
- The capture process relies on the collector's account and submitted metadata. A hash comparison alone cannot prove source authenticity or authorize collection.
- The chain covers the fields serialized into audit entries. It does not independently sign every database field, note or external event. PostgreSQL triggers guard normal updates and deletions on audit and custody tables. The SQLite development mode lacks these triggers.
- An HMAC uses a shared server key. This design lacks independent signatures, external timestamps and a separately anchored latest hash. A privileged party controlling both keys and storage falls outside the lab model. A truncated tail or complete rollback can go unnoticed.
- The PDF embeds a digest of the structured report content. Save JSON when independent content-digest recalculation is needed. A digest computed over the PDF file bytes will be different.

## Handling data

The backend stores encrypted vault files and salted Argon2id password hashes. The private configuration contains operational secrets. Keep its permissions restricted, back it up securely and never publish it. The case metadata, filenames, findings and event descriptions are readable to authorized lab accounts. Working copies and downloaded reports are unencrypted exports. On local development systems, multipart handling can spool uploads to temporary files. Docker routes backend temporary files to tmpfs.

Login tokens are kept in browser session storage and expire according to the configuration. Sign-out removes the browser copy. A password, status or role change advances the server-side session version and revokes previous tokens. Server role checks load the current user for each protected request. Permission guards log role denials. All authenticated users share metadata visibility. A user's role controls actions, without per-case membership restrictions.

Use loopback-only deployment for this project. Real evidence handling would require a separate review of operator identity, trust boundaries, key management, upload handling, retention, recovery and independent audit anchoring. The current scans and charts assume a classroom-sized database.



## Standalone classroom file

The portable HTML runs in one browser tab. It embeds only generated training samples, uses temporary keys and loses changes on reload. Anyone controlling the browser can inspect or alter its state. Its access controls and chain illustrate the workflow. Use the full application to demonstrate PostgreSQL persistence, trigger enforcement and FastAPI authorization.
