# EvidenceChain API

The API root is `http://127.0.0.1:8000/api/v1`. The running server exposes [Swagger UI](http://127.0.0.1:8000/docs) and [the generated schema](http://127.0.0.1:8000/openapi.json). Use UUIDs from the API in paths. The human-readable case number and evidence code are display identifiers.

Submit a username and password to `POST /auth/login`. Subsequent calls use the returned bearer token in the Authorization header. Protected routes return 401 for an invalid session and 403 for disallowed roles. Validation errors use a structured error object with a message and optional field details.

**Managers** below means administrator, investigator or evidence custodian. **Working roles** adds analyst. **All** means all authenticated users.

| Route after the API root | Access | Input or response |
| --- | --- | --- |
| GET /health | Public | Database status, upload extensions and file size limit |
| POST /auth/login, GET /auth/me | Login, then all | Session and user profile |
| POST /auth/change-password | All | current_password and new_password. Sign in again after success |
| GET /users/directory | All | Display names, usernames, IDs, roles and active state. The interface only offers active recipients |
| GET or POST /users, PATCH /users/{id} | Administrator | Create a user or update role, is_active, unlock_account and optional new_password |
| GET /dashboard/stats, GET /dashboard/custody | All | Counts, 30 UTC calendar days and workspace event index |
| POST /cases, PATCH /cases/{id}/status | Managers | Create a case or set its status |
| PATCH /cases/{id} | Managers | title, description and lead_investigator_id. The case number is immutable |
| GET /cases, GET /cases/{id} | All | Case summaries and item counts |
| POST /evidence | Managers | Multipart file, case_id, description, source_device, acquisition_method, acquisition_location and optional acquired_at and notes |
| GET /evidence, GET /evidence/{id} | All | Optional case_id filter or complete record |
| GET /evidence/{id}/custody | All | Oldest event first |
| POST /evidence/{id}/transfer | Managers | to_user_id, reason and optional notes |
| POST /evidence/{id}/access | Working roles | ACCESSED, STORED or RELEASED, with a reason. Analysts can record ACCESSED only |
| POST /evidence/{id}/examine | Admin, investigator, analyst | tool_name, findings and optional version and working digest |
| GET /evidence/{id}/download | Working roles | Decrypted working copy, records an access event |
| POST /evidence/{id}/verify | All | Stored authentication and digest comparison |
| POST /evidence/{id}/verify-copy | All | Candidate in multipart field file |
| GET /audit, GET /audit/entries/{id} | All | Paginated entries or a single entry with hash and HMAC |
| GET /audit/verify | All | Chain validity, first failure and block results |
| GET /reports | All | Latest 100 report records |
| GET /reports/evidence/{id}, GET /reports/case/{id} | All | Download with format=PDF or format=JSON. Each request records an export |

A candidate mismatch is a successful comparison request with HTTP 200 and `match=false`. A stored authentication failure blocks working-copy download with HTTP 409. Use the included Postman collection for executable request bodies and assertions.


Closed or archived cases reject new registrations with HTTP 409. Changing access, resetting a password or changing your own password invalidates prior tokens. The client handles HTTP 401 by returning to the sign-in page.
