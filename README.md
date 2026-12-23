# EvidenceChain

**Digital evidence integrity and chain of custody manager**  
Project 21 · CSC-252 Information Security · Namal InfoSec Suite

**The full application** uses PostgreSQL and FastAPI. It retains account and custody history across restarts and encrypts uploaded evidence. A fresh installation contains one case and exactly three synthetic evidence items.

For a portable session, open **EvidenceChain-Preview.html** directly in Chrome or Firefox. Choose a temporary password for `admin`. Users and files exist only in this tab until reload. The preview uses local Web Crypto and a separate, temporary audit chain. It never connects to the database. The slide deck is under **How it works → Present** in both versions.

## Presenting at a forum

Start the application and sign in before sharing your screen. Open **How it works → Present** to use the nine-slide presentation. Use the arrow keys to advance and Escape to return to the workspace. For the live case review, use the three records in **CASE-2026-001**. Describe the scenario as fictional. The authentication log shows two failed attempts seven seconds apart. It cannot identify a person or prove successful access. Open the custody timeline, verify the incident brief and export the report. Avoid projecting passwords, private keys, personal data or infrastructure settings.

## Start the full application

Extract the ZIP before running commands. Use a terminal in the folder containing `start.py`. On Linux, from the download directory:

```bash
unzip EvidenceChain.zip
cd EvidenceChain
python3 start.py
```

The default launcher needs Python 3.11 or later, Docker with the Compose plugin, and access to package registries during the first build. Start the Docker service first. On Arch-based Linux with Docker installed, use `sudo systemctl start docker` if needed. Run the launcher as a user authorized to use Docker.

1. The launcher creates a private `.env` with distinct random keys, builds the frontend, starts FastAPI and PostgreSQL 16, and applies the Alembic migration.
2. On an empty database, choose and confirm an 8–128 character **administrator password** in the terminal. Typing is hidden. Only `admin` uses this password. Choose a unique password.
3. Open [the application](http://localhost:5173) and sign in as `admin` with that password. On an empty database, setup creates the fictional case **CASE-2026-001** with three evidence items. The SSH log and terminal capture have verified copies. The incident brief awaits its first check. Existing databases keep their records.
4. Visit [the API reference](http://localhost:8000/docs) or [the health check](http://localhost:8000/api/v1/health). The main app uses locally bundled assets.

Use `docker compose down` to stop. To restart after setup, use `docker compose up -d --wait`. Keep the named volumes and private `.env` together. Losing the original keys prevents access to stored files and validation of old logs. Do not regenerate keys for an existing vault.

### Run without Docker

For development, install Python 3.12 with venv support, Node.js 22+ and npm. On Windows, substitute `py` for `python3`.

```bash
python3 start.py --local
```

This creates `backend/.venv`, installs dependencies, migrates the database, prompts for the administrator password on first use and runs FastAPI and Vite. Open [127.0.0.1:5173](http://127.0.0.1:5173). Stop with Ctrl+C. The default local database is SQLite, which lacks the PostgreSQL append-only triggers. For the course stack use the Docker route or supply a private `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DB` for an existing empty PostgreSQL database. Local and Docker databases are separate.

## Manage users and cases

1. **Add a user** from the dashboard or **Users → Add user**. Enter the full name, unique username, email and initial password. Select a role to see its permissions. Choose **Create account**. The new user can sign in immediately. The server controls the assigned role.
2. **Edit access** under **Users → Edit**. Set or reset a password, change the role, clear a lockout, or choose **Disabled** to revoke access. Restore access with **Active**. A role, password or status change invalidates existing sign-ins. Administrators cannot disable or demote themselves. Any signed-in user can change their own password with the key icon in the header.
3. **Add a case** with **New case**. Enter a unique number, title, lead and optional description. Open **Cases → a case → Edit case** to update its details. The case number remains fixed.
4. **Close or archive a case** by choosing the status on its detail page and selecting **Save status**. Choose **Open** or **In progress** to accept new evidence again. Archived items remain searchable under **Cases → Archived**. The evidence, timeline and reports stay accessible for review.
5. **Preserve history.** A disabled account retains its event attribution. Archiving keeps the investigation record. The module deliberately omits permanent deletion of evidence, users, cases and audit history.

### Accounts and permissions

The usernames below identify the roles in the controlled case. On a fresh installation, only `admin` has a known password. Use **Users → Edit** to set a separate password for any other sample identity you want to use, or add individual team accounts.

**Upgrading an existing lab** — Back up the private `.env`, vault and database together. Keep them in the same project and run `python3 start.py` to apply migrations. Existing users keep their passwords. If your previous lab used a shared password, change the admin password and set distinct passwords for each remaining user before sharing access.

| Lab username | Primary tasks |
| --- | --- |
| `admin` | Every evidence operation, account management and role changes |
| `investigator` | Cases, registration, custody, examinations and verification |
| `custodian` | Cases, acquisition, storage, transfers and release |
| `analyst` | Working copies, access events, examinations and verification |
| `auditor` | Metadata, integrity checks, audit review and reports |

All five roles can verify and export reports. A check adds a timeline entry. Only the first three roles can register evidence. This workspace shares case visibility across accounts. Use only synthetic or instructor-authorized samples and keep sensitive information out of filenames, descriptions and notes.

## Five-minute case review

1. To verify an existing file, open the incident brief in **Evidence vault** and select **Verify integrity**. To register another file, select **New case**. Use an unused case number such as `CASE-2026-002` and a title.
2. Choose **Register evidence**. Select `samples/original.txt`, source `WS-07`, method `Read-only export`, location `Evidence intake room`, and a short description. The two digests appear immediately. The stored check is pending.
3. Use **Record event → Transfer custody**. Choose the analyst and enter a reason. As the analyst or administrator, log an access and examination with a tool and findings. The file timeline runs from oldest to newest.
4. Select **Verify integrity → Run verification**. Confirm a match. In **Compare a copy**, compare `original.txt` and `changed.txt` one after the other. They differ in a single byte. The changed candidate fails while the verified original remains intact.
5. Select **Export report** for PDF or JSON. Open **Audit trail → Verify chain**, inspect a link, then download **Audit report**. The latter is a JSON snapshot of the chain verification results.

Use Ctrl+K to search for a filename, case ID or digest. The dashboard uses UTC calendar days. Record details use local time. Integrity checks count stored and candidate checks, including failed ones. The integrity chart counts each file once using its last explicit stored-copy check. Case and evidence report exports run fresh checks without replacing that dashboard status.

## Tests and documentation

- [Setup and test results](docs/test_evidence.md) includes Pytest, Chromium and Postman instructions.
- [Architecture and workflow](docs/architecture_and_workflow.md) explains the diagrams and processing stages.
- [REST API](docs/api_documentation.md) maps the routes and roles.
- [Lab boundaries](docs/security_analysis.md) describes what the records prove and where to use caution.
- [Speaker guide](docs/presentation_outline.md) maps the nine slides to a 10–15 minute presentation.
- [Postman collection](docs/EvidenceChain.postman_collection.json) has 34 ordered requests. [Sample report](docs/test-results/sample-report.pdf) and [JSON example](docs/test-results/sample-report.json) are separate exports of the same synthetic item.

## Source control and integration

Use `frontend/src/pages` for screen logic, `frontend/src/components` for shared controls, `backend/routers` for REST endpoints, `backend/services` for processing and `backend/alembic` for schema changes. The Vite proxy and Nginx forward `/api`. Set `VITE_API_BASE_URL` at build time if a course gateway uses a different API URL.

The ZIP includes a Git ignore file and a GitHub Actions workflow. To publish into an existing class repository, copy the source into the assigned module folder on a branch, review the staged files and use the class submission workflow. For a new empty private repository, from this folder:

```bash
git init -b main
git add .
git status --short
git commit -m "Build EvidenceChain forensic evidence module"
git remote add origin https://github.com/YOUR-TEAM/YOUR-REPOSITORY.git
git push -u origin main
```

Replace the remote with your group's actual repository. Keep `.env`, local databases, runtime evidence and real reports out of Git. The examples under `docs/test-results` contain generated data only.

## Credits

This revision builds on the supplied EvidenceChain source archive and retains its three original evidence types. The controlled case includes the original SSH log with a revised terminal capture and incident brief. OpenAI ChatGPT/Codex assisted with the React redesign, startup automation, API changes, generated lab fixtures, tests, documentation and presentation. Each member should review and be able to modify the parts they present. Confirm additional libraries with your instructor.

| Dependency | Purpose |
| --- | --- |
| React, React Router, Vite, Tailwind, PostCSS, Autoprefixer | Components, routing, frontend build and styling |
| Lucide React and Inter via Fontsource | Icons and locally bundled type |
| FastAPI, Uvicorn, Pydantic Settings, python-dotenv and python-multipart | API serving, validation, configuration and uploads |
| SQLAlchemy, Alembic, psycopg and PostgreSQL | Data models, migrations, connections and durable lab records |
| Python hashlib, PyCA cryptography, argon2-cffi and PyJWT | Digests, AES-GCM and HMAC, password hashing and login tokens |
| ReportLab and Pillow | PDF output and generated training fixtures |
| Pytest, HTTPX, Playwright, Postman and Newman | Automated API and browser verification |
| Docker Compose and Nginx | Local packaging, static hosting and API routing |

The optional standalone version uses browser Web Crypto for temporary PBKDF2 password checks, hashing, encryption and a page-local HMAC key. Its offline PDF uses a compact Latin text layout. Choose JSON for full Unicode content. The normal web build excludes the offline data adapter and uses the Python services.

The interactive charts and fingerprint illustration use SVG in the project source. There are no third-party evidence datasets. See [frontend notices](docs/frontend-notices.txt) for the bundled libraries and font.
