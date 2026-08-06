"""Manage the reusable local Docker runner used by execute_python."""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from promo_intelligence.copilot import ROOT, Settings

IMAGE = "promotion-copilot-runner:local"
ALLOWED_ARTIFACT_SUFFIXES = {".png", ".csv", ".json", ".txt"}
BANNED_IMPORTS = {"os", "psycopg2", "requests", "socket", "subprocess", "urllib"}


def _docker(*args: str, **kwargs: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        **kwargs,
    )


def build_image() -> None:
    _docker("build", "-t", IMAGE, str(ROOT / "docker" / "copilot-runner"))


def stop_container(settings: Settings) -> None:
    subprocess.run(
        ["docker", "rm", "-f", settings.container_name],
        capture_output=True,
        text=True,
        check=False,
    )


def start_container(settings: Settings, recreate: bool = False) -> None:
    existing = subprocess.run(
        ["docker", "inspect", "-f", "{{.State.Running}}", settings.container_name],
        capture_output=True,
        text=True,
        check=False,
    )
    if existing.returncode == 0 and existing.stdout.strip() == "true" and not recreate:
        return
    stop_container(settings)
    _docker(
        "run",
        "-d",
        "--name",
        settings.container_name,
        "--read-only",
        "--tmpfs",
        "/work:rw,nosuid,nodev,mode=1777,size=128m",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,mode=1777,size=64m",
        "--memory",
        "512m",
        "--cpus",
        "1",
        "--pids-limit",
        "64",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "-e",
        f"COPILOT_DB_HOST={settings.db_host}",
        "-e",
        f"COPILOT_DB_PORT={settings.db_port}",
        "-e",
        f"COPILOT_DB_NAME={settings.db_name}",
        "-e",
        f"COPILOT_DB_USER={settings.db_user}",
        "-e",
        f"COPILOT_DB_PASSWORD={settings.db_password}",
        "-e",
        f"CODE_MAX_ROWS={settings.code_max_rows}",
        IMAGE,
    )


def _trim(value: str, maximum: int, secrets: tuple[str, ...]) -> tuple[str, bool]:
    for secret in secrets:
        if secret:
            value = value.replace(secret, "[REDACTED]")
    if len(value) <= maximum:
        return value, False
    return value[:maximum] + "\n...[truncated]", True


def _validate_code(code: str) -> None:
    tree = ast.parse(code)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    blocked = imported & BANNED_IMPORTS
    if blocked:
        raise ValueError(
            "Blocked imports " + repr(sorted(blocked))
            + "; use copilot_runtime.query for database access"
        )


def execute_python(code: str, settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or Settings.from_env()
    if not code.strip() or len(code) > 50_000:
        raise ValueError("Python code must contain between 1 and 50,000 characters")
    _validate_code(code)
    start_container(settings)
    call_id = uuid.uuid4().hex
    remote_dir = f"/work/{call_id}"
    wrapper = f"""import os
from pathlib import Path
work = Path({remote_dir!r})
work.mkdir(parents=True, exist_ok=False)
os.chdir(work)
os.environ['COPILOT_ARTIFACT_DIR'] = str(work / 'artifacts')
exec(compile({code!r}, '<copilot>', 'exec'), {{'__name__': '__main__'}})
"""
    started = time.perf_counter()
    timed_out = False
    try:
        completed = subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                settings.container_name,
                "timeout",
                "--signal=KILL",
                str(settings.code_timeout_seconds),
                "python",
                "-",
            ],
            input=wrapper,
            capture_output=True,
            text=True,
            timeout=settings.code_timeout_seconds + 5,
            check=False,
        )
    except subprocess.TimeoutExpired:
        timed_out = True
        stop_container(settings)
        completed = subprocess.CompletedProcess([], 124, "", "Execution timed out")
    output_dir = ROOT / "artifacts" / "copilot" / call_id
    output_dir.mkdir(parents=True, exist_ok=True)
    if not timed_out:
        listing = subprocess.run(
            [
                "docker",
                "exec",
                settings.container_name,
                "python",
                "-c",
                "import json,pathlib; p=pathlib.Path(" + repr(remote_dir + "/artifacts")
                + "); print(json.dumps([x.name for x in p.glob('*') "
                "if x.is_file() and not x.is_symlink()]))",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        names = json.loads(listing.stdout) if listing.returncode == 0 else []
        for name in names:
            if Path(name).name != name or Path(name).suffix.lower() not in ALLOWED_ARTIFACT_SUFFIXES:
                continue
            content = subprocess.run(
                [
                    "docker",
                    "exec",
                    settings.container_name,
                    "cat",
                    f"{remote_dir}/artifacts/{name}",
                ],
                capture_output=True,
                check=False,
            ).stdout
            if len(content) <= 5_000_000:
                (output_dir / name).write_bytes(content)
        subprocess.run(
            ["docker", "exec", settings.container_name, "rm", "-rf", remote_dir],
            capture_output=True,
            text=True,
            check=False,
        )
    artifacts = []
    for path in output_dir.glob("*"):
        if path.is_file() and path.suffix.lower() in ALLOWED_ARTIFACT_SUFFIXES:
            if path.suffix.lower() in {".csv", ".json", ".txt"}:
                content = path.read_text(encoding="utf-8", errors="replace")
                for secret in (settings.db_password, settings.api_key):
                    content = content.replace(secret, "[REDACTED]")
                path.write_text(content, encoding="utf-8")
            artifacts.append(str(path.resolve()))
        else:
            path.unlink()
    if not artifacts:
        output_dir.rmdir()
    secrets = (settings.db_password, settings.api_key)
    stdout, stdout_cut = _trim(
        completed.stdout, settings.code_max_output_chars, secrets
    )
    stderr, stderr_cut = _trim(
        completed.stderr, settings.code_max_output_chars, secrets
    )
    return {
        "status": "timeout" if timed_out or completed.returncode in {124, 137} else (
            "ok" if completed.returncode == 0 else "error"
        ),
        "stdout": stdout,
        "stderr": stderr,
        "artifacts": artifacts,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "truncated": stdout_cut or stderr_cut,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "start", "smoke", "stop"))
    args = parser.parse_args()
    settings = Settings.from_env()
    if args.action == "build":
        build_image()
    elif args.action == "start":
        start_container(settings, recreate=True)
    elif args.action == "stop":
        stop_container(settings)
    else:
        result = execute_python(
            "from copilot_runtime import query\n"
            "df=query('SELECT products_sold, stores, households, coupon_campaigns "
            "FROM analytics.copilot_data_overview')\n"
            "print(df.to_string(index=False))",
            settings,
        )
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
