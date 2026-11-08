"""Provision a private, dedicated CRM company without borrowing another company's secrets.

Requires an immutable app image, reviewed source/UI and a schema-only bundle.
Public-domain routing and provider integrations are separate explicit setup steps.
"""

import argparse
import base64
import datetime
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import time
from urllib.request import urlopen
import uuid


AUTH_IMAGE = "supabase/gotrue:v2.197.0@sha256:1736a63078f5922b198c4cbe50f80ab9a2d3b54fe8b7b6cfb2e9dc5dbbc12c6b"
EDGE_IMAGE = (
    "nginx:1.28-alpine@sha256:a8b39bd9cf0f83869a2162827a0caf6137ddf759d50a171451b335cecc87d236"
)


def token(secret, role):
    def encode(value):
        return (
            base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode())
            .decode()
            .rstrip("=")
        )

    message = (
        encode({"alg": "HS256", "typ": "JWT"})
        + "."
        + encode(
            {
                "role": role,
                "iss": "supabase",
                "iat": int(time.time()),
                "exp": int(time.time()) + 365 * 86400,
            }
        )
    )
    return (
        message
        + "."
        + base64.urlsafe_b64encode(
            hmac.new(secret.encode(), message.encode(), hashlib.sha256).digest()
        )
        .decode()
        .rstrip("=")
    )


def write_private(path, content):
    with path.open("x", encoding="utf-8", newline="\n") as output:
        output.write(content)
    path.chmod(0o600)


def run(label, args, *, cwd=None, input=None, timeout=180):
    result = subprocess.run(
        args,
        cwd=cwd,
        input=input,
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=timeout,
    )
    if result.returncode:
        # Commands can carry secrets over stdin; never echo stdout/stderr automatically.
        raise RuntimeError(
            label + " failed (exit " + str(result.returncode) + "); instance not ready"
        )
    return result.stdout


def retain_image(image):
    """Keep a named reference when another application's latest tag is replaced."""
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("Use an immutable local application image ID")
    actual = run("Verify retained application image", ["docker", "image", "inspect", "--format", "{{.Id}}", image]).strip()
    if actual != image:
        raise ValueError("Application image identity does not match")
    tag = "crm-template-retained:" + image.removeprefix("sha256:")
    run("Retain company application image", ["docker", "tag", image, tag])
    if run("Verify company image reference", ["docker", "image", "inspect", "--format", "{{.Id}}", tag]).strip() != image:
        raise ValueError("Retained application image identity does not match")
    return tag


def service_stack(image, source, ui):
    limits = {
        "restart": "unless-stopped",
        "cpus": 0.5,
        "mem_limit": "256m",
        "logging": {"driver": "json-file", "options": {"max-size": "5m", "max-file": "2"}},
    }
    return {
        "services": {
            "postgres": {
                **limits,
                "image": "postgres:16-alpine@sha256:57c72fd2a128e416c7fcc499958864df5301e940bca0a56f58fddf30ffc07777",
                "mem_limit": "384m",
                "environment": {
                    "POSTGRES_USER": "bootstrap",
                    "POSTGRES_DB": "tenant",
                    "POSTGRES_PASSWORD": "${BOOTSTRAP_PASSWORD}",
                },
                "volumes": ["pgdata:/var/lib/postgresql/data"],
                "healthcheck": {
                    # The entrypoint's temporary bootstrap server accepts Unix
                    # sockets before initialization finishes, but not TCP.
                    "test": ["CMD", "pg_isready", "-h", "127.0.0.1", "-U", "bootstrap", "-d", "postgres"],
                    "interval": "2s",
                    "timeout": "3s",
                    "retries": 30,
                },
            },
            "auth": {
                **limits,
                "image": AUTH_IMAGE,
                "depends_on": {"postgres": {"condition": "service_healthy"}},
                "environment": {
                    "GOTRUE_API_HOST": "0.0.0.0",
                    "GOTRUE_API_PORT": "9999",
                    "API_EXTERNAL_URL": "${PUBLIC_URL}",
                    "GOTRUE_DB_DRIVER": "postgres",
                    "GOTRUE_DB_DATABASE_URL": "postgres://tenant_auth:${AUTH_DB_PASSWORD}@postgres:5432/tenant",
                    "GOTRUE_SITE_URL": "${PUBLIC_URL}",
                    "GOTRUE_DISABLE_SIGNUP": "true",
                    "GOTRUE_JWT_ADMIN_ROLES": "service_role",
                    "GOTRUE_JWT_AUD": "authenticated",
                    "GOTRUE_JWT_DEFAULT_GROUP_NAME": "authenticated",
                    "GOTRUE_JWT_EXP": "3600",
                    "GOTRUE_JWT_SECRET": "${AUTH_JWT_SECRET}",
                    "GOTRUE_EXTERNAL_EMAIL_ENABLED": "true",
                    "GOTRUE_MAILER_AUTOCONFIRM": "true",
                },
            },
            "postgrest": {
                **limits,
                "image": "postgrest/postgrest:v12.2.3@sha256:729bf65c733b73f5b52777f0e4b853f22ed73aa67a22d38269d289779b0a8401",
                "depends_on": {"postgres": {"condition": "service_healthy"}},
                "environment": {
                    "PGRST_DB_URI": "postgres://tenant_rest:${REST_DB_PASSWORD}@postgres:5432/tenant",
                    "PGRST_DB_SCHEMAS": "public",
                    "PGRST_DB_ANON_ROLE": "alsaeb_api",
                    "PGRST_JWT_SECRET": "${POSTGREST_JWT_SECRET}",
                    "PGRST_DB_MAX_ROWS": "10000",
                },
            },
            "app": {
                **limits,
                "image": image,
                "mem_limit": "768m",
                "cpus": 1,
                "env_file": ["app.env"],
                "depends_on": ["postgrest", "auth"],
                "volumes": [str(source) + ":/app:ro", "./uploads:/app/uploads"],
                "command": [
                    "gunicorn",
                    "-w",
                    "1",
                    "-k",
                    "gthread",
                    "--threads",
                    "4",
                    "--timeout",
                    "90",
                    "-b",
                    "0.0.0.0:5000",
                    "app:app",
                ],
                "healthcheck": {
                    "test": ["CMD", "curl", "-fsS", "http://localhost:5000/api/config"],
                    "interval": "5s",
                    "timeout": "4s",
                    "retries": 20,
                },
            },
            "edge": {
                **limits,
                "image": EDGE_IMAGE,
                "mem_limit": "96m",
                "depends_on": ["app", "auth"],
                "ports": ["127.0.0.1:${APP_PORT}:443"],
                "networks": ["default", "ingress"],
                "volumes": [
                    "./nginx.conf:/etc/nginx/conf.d/default.conf:ro",
                    "./tls:/etc/nginx/tls:ro",
                    str(ui) + ":/usr/share/nginx/html/app:ro",
                ],
            },
            "worker": {
                **limits,"image":image,"mem_limit":"512m","env_file":["app.env"],
                "depends_on":{"app":{"condition":"service_healthy"}},
                "volumes":[str(source)+":/app:ro","./uploads:/app/uploads"],
                "command":["python","company_worker_service.py"],
                "healthcheck":{"test":["CMD","python","-c","import company_workflow_store as s;raise SystemExit(0 if s.worker_status()['available'] else 1)"],"interval":"15s","timeout":"5s","retries":4},
            },
        },
        "networks": {"default": {"internal": True}, "ingress": {}},
        "volumes": {"pgdata": {}},
    }


def provision(args):
    if not re.fullmatch(r"[a-z][a-z0-9-]{2,30}", args.slug):
        raise ValueError("Invalid company slug")
    if not args.name.strip() or len(args.name) > 160 or any(x in args.name for x in "\r\n=$"):
        raise ValueError("Invalid company name")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", args.owner_email):
        raise ValueError("Invalid new owner email")
    if not 1024 <= args.port <= 65535:
        raise ValueError("Invalid private port")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", args.app_image):
        raise ValueError("Use an immutable local application image ID")
    root = args.root.resolve()
    directory = root / args.slug
    if directory.exists():
        raise ValueError("Instance already exists; no existing files or accounts were changed")
    for path in (args.source, args.ui, args.bundle):
        if not path.resolve().is_dir():
            raise ValueError("A reviewed input directory is missing")
    if not (args.ui / "index.html").is_file():
        raise ValueError("UI build is missing")
    manifest = json.loads((args.bundle / "manifest.json").read_text())
    if (
        hashlib.sha256((args.bundle / "schema.sql").read_bytes()).hexdigest()
        != manifest["schema_sha256"]
    ):
        raise ValueError("Schema bundle does not match manifest")
    if shutil.disk_usage(root if root.exists() else root.parent).free < 3 * 1024**3:
        raise ValueError("Insufficient free space for isolated acceptance instance")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", args.port))
    retain_image(args.app_image)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.mkdir(mode=0o700)
    org = str(uuid.uuid4())
    public = "https://127.0.0.1:" + str(args.port)
    values = {
        name: secrets.token_hex(32)
        for name in (
            "BOOTSTRAP_PASSWORD",
            "DB_PASSWORD",
            "AUTH_DB_PASSWORD",
            "REST_DB_PASSWORD",
            "AUTH_JWT_SECRET",
            "POSTGREST_JWT_SECRET",
            "FILE_SIGN_KEY",
            "SECRET_KEY",
            "CRON_SECRET",
        )
    }
    values.update(APP_PORT=str(args.port), PUBLIC_URL=public)
    write_private(directory / ".env", "\n".join(k + "=" + v for k, v in values.items()) + "\n")
    app_env = {
        "COMPANY_NAME": args.name,
        "PUBLIC_URL": public,
        "COMPANY_COORDINATOR_NAME": "منسق الفريق",
        "DEFAULT_ORG_ID": org,
        "MULTI_TENANT": "1",
        "CRM_LICENSE_REQUIRED": "1",
        "FLASK_ENV": "production",
        "FLASK_DEBUG": "0",
        "LOCAL_POSTGREST_URL": "http://postgrest:3000",
        "LOCAL_PG_DSN": "postgres://tenant_owner:"
        + values["DB_PASSWORD"]
        + "@postgres:5432/tenant",
        "POSTGREST_JWT_SECRET": values["POSTGREST_JWT_SECRET"],
        "POSTGREST_DB_ROLE": "alsaeb_api",
        "SUPABASE_URL": "http://edge:8080",
        "SUPABASE_PUBLIC_URL": public,
        "SUPABASE_ANON_KEY": token(values["AUTH_JWT_SECRET"], "anon"),
        "SUPABASE_SERVICE_KEY": token(values["AUTH_JWT_SECRET"], "service_role"),
        "FILE_STORAGE_PATH": "/app/uploads",
        "FILE_SIGN_KEY": values["FILE_SIGN_KEY"],
        "SECRET_KEY": values["SECRET_KEY"],
        "CRON_SECRET": values["CRON_SECRET"],
        "RATE_LIMIT_BACKEND": "db",
        "OPENAI_COMPANY_MODEL": "gpt-6-astra",
    }
    write_private(directory / "app.env", "\n".join(k + "=" + v for k, v in app_env.items()) + "\n")
    write_private(
        directory / "bootstrap.env",
        "PG_BOOTSTRAP_DSN=postgres://bootstrap:"
        + values["BOOTSTRAP_PASSWORD"]
        + "@postgres:5432/tenant\n",
    )
    uploads = directory / "uploads"
    uploads.mkdir(mode=0o750)
    os.chown(uploads, 1000, 1000)
    (directory / "tls").mkdir(mode=0o700)
    run(
        "Private test certificate",
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "30",
            "-keyout",
            str(directory / "tls/key.pem"),
            "-out",
            str(directory / "tls/cert.pem"),
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1,DNS:localhost",
        ],
    )
    (directory / "tls/key.pem").chmod(0o600)
    nginx = """server {
 listen 443 ssl;
 listen 8080;
 ssl_certificate /etc/nginx/tls/cert.pem;
 ssl_certificate_key /etc/nginx/tls/key.pem;
 client_max_body_size 20m;
 location = / { return 302 /app/; }
 location /app/ { root /usr/share/nginx/html; try_files $uri $uri/ /app/index.html; }
 location /auth/v1/ { proxy_pass http://auth:9999/; proxy_set_header Host $http_host; }
 location / { proxy_pass http://app:5000; proxy_set_header Host $http_host; proxy_set_header X-Forwarded-Proto https; }
}
"""
    write_private(directory / "nginx.conf", nginx)
    write_private(
        directory / "compose.json",
        json.dumps(
            service_stack(args.app_image, args.source.resolve(), args.ui.resolve()), indent=2
        ),
    )
    state = {
        "slug": args.slug,
        "company_name": args.name,
        "owner_email": args.owner_email,
        "license_mode": args.license_mode,
        "organization_id": org,
        "status": "creating",
        "phase": "database",
        "port": args.port,
        "private_url": public,
        "schema_source_commit": manifest["source_commit"],
        "app_image": args.app_image,
        "external_providers_configured": False,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    launch(args, directory, values, state)


def launch(args, directory, values, state):
    # Nested writable mount needs its empty mountpoint before /app becomes read-only.
    (args.source / 'uploads').mkdir(exist_ok=True)
    status_path = directory / "status.json"

    def checkpoint(phase):
        state["phase"] = phase
        status_path.write_text(json.dumps(state, indent=2))
        status_path.chmod(0o600)

    compose = ["docker", "compose", "-p", args.slug, "-f", str(directory / "compose.json")]
    try:
        checkpoint("database")
        run("Create private database", compose + ["up", "-d", "--wait", "postgres"], cwd=directory)
        if not state.get("schema_receipt"):
            params = {
                "slug": args.slug,
                "company_name": args.name,
                "org_id": state['organization_id'],
                "db_password": values["DB_PASSWORD"],
                "auth_db_password": values["AUTH_DB_PASSWORD"],
                "rest_db_password": values["REST_DB_PASSWORD"],
            }
            initialized = run(
                "Initialize verified empty schema",
                [
                    "docker",
                    "run",
                    "--rm",
                    "-i",
                    "--user",
                    "0:0",
                    "--network",
                    args.slug + "_default",
                    "--env-file",
                    str(directory / "bootstrap.env"),
                    "-v",
                    str(args.source.resolve()) + ":/app:ro",
                    "-v",
                    str(args.bundle.resolve()) + ":/bundle:ro",
                    args.app_image,
                    "python",
                    "deploy/saas/initialize_company.py",
                ],
                input=json.dumps(params),
            )
            state["schema_receipt"] = json.loads(initialized)
        checkpoint("services")
        run("Start isolated services", compose + ["up", "-d"], cwd=directory, timeout=360)
        app_id = run("Locate company app", compose + ["ps", "-q", "app"], cwd=directory).strip()
        for _attempt in range(40):
            health = run(
                "Read company app health",
                ["docker", "inspect", "--format", "{{.State.Health.Status}}", app_id],
            ).strip()
            if health == "healthy":
                break
            time.sleep(2)
        else:
            raise RuntimeError("Company application health did not pass")
        # An internal-only Docker network suppresses host port publishing. Verify
        # the actual user-facing TLS listener, not merely container-local health.
        context=ssl.create_default_context(cafile=str(directory/'tls/cert.pem'))
        for _attempt in range(20):
            try:
                with urlopen(state['private_url']+'/api/config',context=context,timeout=4) as response:
                    healthy=json.load(response).get('branding',{}).get('company_name')==args.name
                if healthy:break
            except (OSError,ValueError) as exc:
                logging.getLogger(__name__).debug('Waiting for private HTTPS health (%s)',type(exc).__name__)
            time.sleep(2)
        else:raise RuntimeError('Private HTTPS company identity check failed')
        checkpoint("migrations")
        run(
            "Apply later migrations",
            compose + ["exec", "-T", "app", "python", "scripts/migrate.py"],
            cwd=directory,
        )
        run('Initialize company entitlement',compose+['exec','-T','app','python','-m','deploy.saas.initialize_access'],cwd=directory,
            input=json.dumps({'mode':state.get('license_mode','evaluation'),'created_at':state['created_at']}))
        checkpoint("owner")
        password = secrets.token_urlsafe(24)
        # Preserve the new credential if Auth succeeds but the employee write fails.
        # Resume never resets/adopts an existing account to work around that failure.
        write_private(directory / "owner-access.json", json.dumps({"email": args.owner_email, "password": password}))
        # The auth service may still be applying its own first-run migrations.
        for _attempt in range(40):
            ready = run(
                "Read private auth health",
                compose
                + [
                    "exec",
                    "-T",
                    "app",
                    "python",
                    "-c",
                    "import requests\ntry: print(requests.get('http://auth:9999/health',timeout=3).status_code)\nexcept requests.RequestException: print(0)",
                ],
                cwd=directory,
            ).strip()
            if ready == "200":
                break
            time.sleep(2)
        else:
            raise RuntimeError("Private auth health did not pass")
        result = run(
            "Create new company owner",
            compose
            + [
                "exec",
                "-T",
                "app",
                "python",
                "-m",
                "deploy.saas.bootstrap_owner",
                args.owner_email,
                "--password-stdin",
                args.name,
            ],
            cwd=directory,
            input=password + "\n",
        )
        if "OWNER_OK" not in result:
            raise RuntimeError("New company owner not confirmed")
        state["status"] = "ready_private_acceptance"
        checkpoint("ready")
    except Exception as exc:
        state["status"] = "failed"
        state["error_type"] = type(exc).__name__
        checkpoint(state["phase"])
        raise
    print(json.dumps({k: v for k, v in state.items() if k != "schema_receipt"}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug")
    parser.add_argument("name")
    parser.add_argument("--owner-email", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--root", type=Path, default=Path("/srv/crm-tenants"))
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--ui", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--app-image", required=True)
    parser.add_argument('--license-mode',choices=['evaluation','owned','rental'],default='evaluation')
    provision(parser.parse_args())
