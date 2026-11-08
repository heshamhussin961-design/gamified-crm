"""Security properties of the dedicated, synthetic company deployment."""

from pathlib import PurePosixPath

import jwt
import pytest

from deploy.saas import provision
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


def test_database_health_waits_for_tcp_after_temporary_bootstrap_server():
    stack=service_stack('sha256:'+'a'*64,PurePosixPath('/candidate'),PurePosixPath('/ui'))
    command=stack['services']['postgres']['healthcheck']['test']
    assert command[0]=='CMD' and command[command.index('-h')+1]=='127.0.0.1'
    assert command[command.index('-d')+1]=='postgres'


def test_provision_never_overwrites_existing_secret_file(tmp_path):
    target = tmp_path / "app.env"
    write_private(target, "original")
    with pytest.raises(FileExistsError):
        write_private(target, "replacement")
    assert target.read_text() == "original"


def test_runtime_gets_independent_reference_from_mutable_latest(monkeypatch):
    image='sha256:'+'a'*64
    references={'company-app:latest':image,image:image}
    def engine(label,args):
        if args[1]=='tag':
            references[args[3]]=references[args[2]];return ''
        return references[args[-1]]+'\n'
    monkeypatch.setattr(provision,'run',engine)
    tag=provision.retain_image(image)
    references['company-app:latest']='sha256:'+'b'*64
    assert references[tag]==image and tag!='company-app:latest'


def test_missing_runtime_is_not_silently_replaced(monkeypatch):
    calls=[]
    def missing(label,args):
        calls.append(args);raise RuntimeError('Image unavailable')
    monkeypatch.setattr(provision,'run',missing)
    with pytest.raises(RuntimeError,match='unavailable'):
        provision.retain_image('sha256:'+'a'*64)
    assert len(calls)==1


@pytest.mark.parametrize('results',[
    ['sha256:'+'b'*64],
    ['sha256:'+'a'*64,'','sha256:'+'b'*64],
])
def test_runtime_identity_mismatch_refuses_retention(monkeypatch,results):
    answers=iter(results)
    monkeypatch.setattr(provision,'run',lambda *_args,**_kwargs:next(answers))
    with pytest.raises(ValueError,match='identity'):
        provision.retain_image('sha256:'+'a'*64)


def test_mutable_runtime_reference_rejected_before_docker(monkeypatch):
    monkeypatch.setattr(provision,'run',lambda *_args:pytest.fail('Docker must not run'))
    with pytest.raises(ValueError,match='immutable'):
        provision.retain_image('company-app:latest')
