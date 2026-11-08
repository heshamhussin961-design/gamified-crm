"""Resume an explicitly selected failed private setup, before owner creation only."""

import argparse
import json
from pathlib import Path
import re
from types import SimpleNamespace

from deploy.saas.provision import launch, service_stack


def resume(directory, source, ui, bundle):
    directory = directory.resolve()
    state = json.loads((directory / "status.json").read_text())
    if not re.fullmatch(r"[a-z][a-z0-9-]{2,30}", state["slug"]) or directory.name != state["slug"]:
        raise ValueError("Invalid private instance namespace")
    if (
        state["status"] != "failed"
        or state["phase"] not in ("database", "services", "migrations")
        or (directory / "owner-access.json").exists()
    ):
        raise ValueError(
            "Only failed pre-owner setup can be resumed; existing accounts are never reset"
        )
    for path in (
        source / "deploy/saas/initialize_company.py",
        ui / "index.html",
        bundle / "manifest.json",
    ):
        if not path.is_file():
            raise ValueError("Reviewed source/UI/schema is missing")
    values = dict(
        line.split("=", 1) for line in (directory / ".env").read_text().splitlines() if "=" in line
    )
    args = SimpleNamespace(
        slug=state["slug"],
        name=state["company_name"],
        owner_email=state["owner_email"],
        source=source,
        ui=ui,
        bundle=bundle,
        app_image=state["app_image"],
    )
    # Reuse this instance's keys and database; only bind the explicitly supplied candidate.
    (directory / "compose.json").write_text(
        json.dumps(service_stack(args.app_image, source.resolve(), ui.resolve()), indent=2)
    )
    (directory / "nginx.conf").write_text(
        (directory / "nginx.conf").read_text().replace("Host $host;", "Host $http_host;")
    )
    state["status"] = "creating"
    launch(args, directory, values, state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--ui", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    resume(args.directory, args.source, args.ui, args.bundle)
