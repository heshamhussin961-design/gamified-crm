"""Security properties of the dedicated, synthetic company deployment."""

from pathlib import PurePosixPath

import jwt
import pytest

from deploy.saas.provision import service_stack, token, write_private


def test_company_stack_has_no_shared_auth_data_or_host_control():
    stack = service_stack("sha256:" + "a" * 64, PurePosixPath("/candidate"), PurePosixPath("/ui"))
    assert stack["networks"]["default"]["internal"] is True
    services = stack["services"]
    assert set(services) == {"postgres", "auth", "postgrest", "app", "edge", "worker"}
    assert services["edge"]["ports"] == ["127.0.0.1:${APP_PORT}:443"]
    assert services['edge']['networks']==['default','ingress']
    assert all('networks' not in service for name,service in services.items() if name!='edge')
    assert all("ports" not in service for name, service in services.items() if name != "edge")
    assert services["auth"]["environment"]["GOTRUE_DISABLE_SIGNUP"] == "true"
    assert services["auth"]["environment"]["GOTRUE_DB_DATABASE_URL"].startswith(
        "postgres://tenant_auth:"
    )
    assert services["postgrest"]["environment"]["PGRST_DB_URI"].startswith(
        "postgres://tenant_rest:"
    )
    assert "/candidate:/app:ro" in services["app"]["volumes"]
    assert "./uploads:/app/uploads" in services["app"]["volumes"]
    assert all(
        "docker.sock" not in str(service) and "privileged" not in service
        for service in services.values()
    )
    assert all("mem_limit" in service and "cpus" in service for service in services.values())


def test_company_auth_tokens_are_rejected_by_other_company_secret():
    secret = "a" * 64
    signed = token(secret, "anon")
    assert jwt.decode(signed, secret, algorithms=["HS256"])["role"] == "anon"
    with pytest.raises(jwt.InvalidSignatureError):
        jwt.decode(signed, "b" * 64, algorithms=["HS256"])


def test_provision_never_overwrites_existing_secret_file(tmp_path):
    target = tmp_path / "app.env"
    write_private(target, "original")
    with pytest.raises(FileExistsError):
        write_private(target, "replacement")
    assert target.read_text() == "original"
