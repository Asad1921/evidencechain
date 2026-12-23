"""Start a loopback-only lab using Docker Compose, or --local for SQLite."""

import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)


def init_config():
    if not Path(".env").exists():
        values = {
            k: secrets.token_hex(32)
            for k in (
                "POSTGRES_PASSWORD",
                "JWT_SECRET_KEY",
                "EVIDENCE_MASTER_KEY_HEX",
                "AUDIT_SIGNING_KEY_HEX",
            )
        }
        fd = os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            for line in Path(".env.example").read_text().splitlines():
                name = line.partition("=")[0]
                print(f"{name}={values[name]}" if name in values else line, file=f)
        print(
            "Created .env. Keep it private and back it up with your database and vault.", flush=True
        )


def run(*args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=True)


def docker():
    run("docker", "compose", "up", "--build", "--detach", "--wait")
    run("docker", "compose", "exec", "backend", "python", "scripts/seed_demo.py")
    print("Open http://localhost:5173 and sign in as admin. Stop with docker compose down.")


def local():
    back, front = ROOT / "backend", ROOT / "frontend"
    python = back / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    npm = shutil.which("npm")
    if not npm:
        sys.exit("Install Node.js 22+ and npm for --local.")
    if not python.exists():
        run(sys.executable, "-m", "venv", ".venv", cwd=back)
    run(python, "-m", "pip", "install", "-r", "requirements.txt", cwd=back)
    run(npm, "ci", "--no-fund", "--no-audit", cwd=front)
    run(python, "-m", "alembic", "upgrade", "head", cwd=back)
    run(python, "scripts/seed_demo.py", cwd=back)
    api = subprocess.Popen([python, "-m", "uvicorn", "app.main:app", "--port", "8000"], cwd=back)
    try:
        time.sleep(1)
        if api.poll() is not None:
            sys.exit("Backend did not start. Check port 8000 and the log above.")
        run(npm, "run", "dev", cwd=front)
    except KeyboardInterrupt:
        pass
    finally:
        api.terminate()
        api.wait()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--local", action="store_true", help="Run with Python and Node.js outside Docker"
    )
    args = p.parse_args()
    if not args.local and not shutil.which("docker"):
        sys.exit("Install Docker with Compose or use python3 start.py --local for the SQLite lab.")
    init_config()
    local() if args.local else docker()
