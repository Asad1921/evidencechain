# Verification record

Tests used generated samples only on 22 December 2026. The live stack ran locally on PostgreSQL 16.2 with FastAPI and the Vite production preview. The separate fresh-install check used the SQLite development mode. Docker was unavailable in the test environment, so the Compose launch itself remains unverified.

| Check | Observed result | Saved evidence |
| --- | --- | --- |
| Pytest | 19 passed with two Starlette deprecation warnings | [Pytest output](test-results/pytest.txt) |
| Production bundle | Clean npm install and Vite build succeeded | [Build output](test-results/build.txt) |
| Postman via Newman | 34 requests and 53 assertions, zero failures | [Collection run](test-results/postman.txt) |
| Chromium | Sign-in, add user, change access, disable and restore, password updates, edit and archive cases, registration, handover, access, examination, verification, reports, auditor permissions and seven phone layouts passed | [Browser run](test-results/browser.txt) |
| PostgreSQL | Audit and custody update guards rejected an update in rolled-back checks. The report digest and acquisition hash matched | [Database results](test-results/postgresql.txt) |
| Local launcher | Fresh dependency installation, schema migration, password prompt, login, dashboard and proxy succeeded | [Local setup](test-results/local-setup.txt) |
| Standalone preview | Account, case, evidence, report and audit workflows passed. All nine slides fit 1280 × 720. | [Preview run](test-results/preview.txt) |

## Integrity tests to show in class

| Scenario | Expected and observed result |
| --- | --- |
| Disabled user attempts to sign in | HTTP 403. Reactivation permits a new sign-in. Prior tokens remain invalid |
| Change role or password | Old sign-ins receive HTTP 401. Updated credentials open the permitted interface |
| Archive a case | New registrations receive HTTP 409. Reopening permits registration. Existing hashes are retained |
| New registration | Two acquisition hashes and a Pending status |
| Verify unchanged stored file | Authenticated tag and MATCH |
| Compare original.txt | MATCH, SHA-256 begins `60a65c1d5874` |
| Compare changed.txt | MISMATCH, SHA-256 begins `131f8cb6eaa9`. Both inputs are 42 bytes |
| Download working copy after comparing the changed file | Exact byte match to original.txt |
| Damaged encrypted sample in an isolated Pytest database | GCM_AUTH_FAILED and HTTP 409 on download |
| Altered audit payload in an isolated Pytest database | BROKEN at the changed entry, index 2 |
| Auditor attempts a working-copy download | HTTP 403. Authorized metadata review remains available |

The [sample PDF](test-results/sample-report.pdf) and [sample JSON](test-results/sample-report.json) cover the same generated item. Each export has its own timestamp, digest and audit count. The JSON event label VERIFIED denotes a check attempt. The notes contain the outcome. The PDF presents that label as CHECKED.

## Reproduce the checks

Run from the project root on a lab machine. Use an isolated virtual environment with the backend dependencies installed.

```bash
cd backend
python3 -m pytest -v
cd ../frontend
npm ci
npm run build
```

For a running Docker installation, `docker compose exec backend python -m pytest -v` runs the suite in the backend container. The tests use temporary SQLite databases, generated configuration and independent files.

For Postman, import `docs/EvidenceChain.postman_collection.json`. Set the Postman working directory to the extracted project root so file requests can find `samples/original.txt` and `samples/changed.txt`. Set a private, local environment value for `labPassword` and run the collection in order. It signs in as admin, creates and disables a synthetic user, then creates a synthetic case and history. Avoid saving or exporting the password. The included run used Newman, the Postman collection runner.

For the optional browser test, run these commands from the project root with the app already running. It creates records in the lab and asks for the administrator password. Use a fresh seeded instance with the original lab accounts.

```bash
python3 -m pip install playwright
python3 -m playwright install chromium
python3 docs/browser_check.py
```

To regenerate the standalone preview, install the frontend and backend dependencies, then run `python3 backend/scripts/create_preview.py`. It creates a separate temporary database and embeds only synthetic fixtures. It does not copy your running lab or any access tokens.

