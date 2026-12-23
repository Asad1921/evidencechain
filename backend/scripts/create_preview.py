"""Build a portable interactive classroom demo using a NEW temporary synthetic database."""

import base64
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
FRONT = ROOT / "frontend"


def sample_records(temp):
    # Never connect to the lab database, reuse its keys or include an access token in the HTML.
    os.environ.update(
        DATABASE_URL="sqlite:///" + str(temp / "tour.db"),
        EVIDENCE_STORAGE_DIR=str(temp / "vault"),
        JWT_SECRET_KEY=secrets.token_hex(32),
        EVIDENCE_MASTER_KEY_HEX=secrets.token_hex(32),
        AUDIT_SIGNING_KEY_HEX=secrets.token_hex(32),
    )
    from fastapi.testclient import TestClient
    from app.main import app
    from app.database import Base, engine
    from scripts.seed_demo import seed

    Base.metadata.create_all(engine)
    password = secrets.token_hex(20)
    seed(password)
    prefix = "/api/v1"
    with TestClient(app) as client:
        auth = client.post(prefix + "/auth/login", json={"username": "admin", "password": password})
        auth.raise_for_status()
        client.headers["Authorization"] = "Bearer " + auth.json()["access_token"]
        records = {}

        def get(path):
            result = client.get(prefix + path)
            result.raise_for_status()
            return result.json()

        records["users"] = get("/users")
        records["cases"] = get("/cases")
        records["health"] = get("/health")
        records["health"]["database_dialect"] = "Browser memory"
        records["items"] = [get("/evidence/" + e["id"]) for e in get("/evidence")]
        records["entries"] = list(reversed(get("/audit?limit=500")))
        # The extra downloads touch only this temporary database, after the snapshot.
        records["files"] = {}
        for item in records["items"]:
            res = client.get(prefix + "/evidence/" + item["id"] + "/download")
            res.raise_for_status()
            records["files"][item["id"]] = base64.b64encode(res.content).decode()
    engine.dispose()
    return records


def data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def build():
    with TemporaryDirectory() as d:
        records = sample_records(Path(d))
    subprocess.run(
        [shutil.which("npm"), "run", "build", "--", "--mode", "showcase", "--outDir", "tour-dist"],
        cwd=FRONT,
        check=True,
    )
    build_dir = FRONT / "tour-dist"
    assets = build_dir / "assets"
    mark = data_uri(build_dir / "mark.svg", "image/svg+xml")
    css = next(assets.glob("*.css")).read_text()
    for font in assets.glob("*.woff2"):
        css = css.replace("/assets/" + font.name, data_uri(font, "font/woff2"))
    js = next(assets.glob("*.js")).read_text().replace("/mark.svg", mark)
    js = re.sub("</script", lambda m: "<\\/script", js, flags=re.I)
    payload = json.dumps(records, separators=(",", ":")).replace("<", "\\u003c")
    assert "access_token" not in payload and "password_hash" not in payload
    output = ROOT / "EvidenceChain-Preview.html"
    notices = (ROOT / "docs/frontend-notices.txt").read_text(encoding="utf-8").replace("--", "—")
    output.write_text(
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Sign in · EvidenceChain</title><link rel="icon" href="{mark}"/>
<style>{css}</style></head><body><div id="root"></div>
<script>window.labRecords={payload}</script><script type="module">{js}</script></body><!--{notices}--></html>""",
        encoding="utf-8",
    )
    print("Portable preview created.")


if __name__ == "__main__":
    build()
