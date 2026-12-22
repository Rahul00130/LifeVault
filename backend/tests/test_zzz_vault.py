import io
import json
import os
from time import perf_counter
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from PIL import Image
from pypdf import PdfWriter
import pytest
from sqlalchemy import make_url

from app.core.settings import Settings
from app.main import create_app
from app.services.auth.store import AuthError
from app.services.documents.upload import ClamAV, Verdict, inspect_format
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.storage import EncryptedStore
from test_z_authentication import Browser, config, login, onboard


def synthetic_png():
    target = io.BytesIO()
    Image.new("RGB", (32, 24), (230, 72, 153)).save(target, "PNG")
    return target.getvalue()


def test_file_signature_and_scanner_mapping(tmp_path, monkeypatch):
    assert inspect_format(io.BytesIO(synthetic_png()), "scan.png", len(synthetic_png())) == "image/png"
    with pytest.raises(AuthError):
        inspect_format(io.BytesIO(b"<html>bad"), "paper.txt", 9)
    with pytest.raises(AuthError):
        inspect_format(io.BytesIO(b"invalid png"), "paper.png", 11)
    with pytest.raises(AuthError):
        inspect_format(io.BytesIO(b"synthetic"), "paper.exe", 9)
    scanner = ClamAV(None)
    assert scanner.scan(tmp_path / "fixture") is Verdict.UNAVAILABLE
    executable = tmp_path / "synthetic-scanner.exe"
    executable.touch()
    (tmp_path / "main.cvd").touch()
    daily = tmp_path / "daily.cld"
    daily.write_bytes((b"ClamAV-VDB:example:1:1:1:hash:signature:builder:1").ljust(512))
    assert not ClamAV(executable, tmp_path).signatures_current()
    from time import time
    daily.write_bytes((b"ClamAV-VDB:example:1:1:1:hash:signature:builder:" + str(int(time())).encode()).ljust(512))
    assert ClamAV(executable, tmp_path).signatures_current()
    for code, result in ((0,Verdict.CLEAN), (1,Verdict.DETECTED), (2,Verdict.ERROR)):
        monkeypatch.setattr("app.services.documents.upload.subprocess.run",
                            lambda *args, **kwargs: SimpleNamespace(returncode=code))
        assert ClamAV(executable, tmp_path).scan(tmp_path / "fixture") is result
    def timed_out(*args, **kwargs):
        from subprocess import TimeoutExpired
        raise TimeoutExpired("clamscan", 75)
    monkeypatch.setattr("app.services.documents.upload.subprocess.run", timed_out)
    assert ClamAV(executable, tmp_path).scan(tmp_path / "fixture") is Verdict.ERROR
    (tmp_path / "daily.cld").unlink()
    assert ClamAV(executable, tmp_path).scan(tmp_path / "fixture") is Verdict.UNAVAILABLE


def test_guarded_synthetic_settings():
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_env="test", database_url=None, vault_test_scanner=True)
    with pytest.raises(ValueError):
        Settings(_env_file=None, vault_clamav_executable=Path("relative.exe"))


@pytest.fixture
def environment(tmp_path):
    url = os.getenv("DATABASE_URL") if os.getenv("LIFEVAULT_SCHEMA_TEST") == "1" else None
    if not url or os.name != "nt":
        pytest.skip("Requires disposable PostgreSQL and Windows DPAPI")
    assert make_url(url).database.startswith("lifevault_test_")
    keys = WindowsKeys(tmp_path / "keys")
    keys.initialize()
    store = EncryptedStore(tmp_path/"storage")
    store.prepare()
    settings = Settings(_env_file=None, app_env="test", database_url=url, document_key_root=keys.root,
                        local_storage_root=tmp_path/"storage", vault_test_scanner=True,
                        vault_max_file_bytes=20480, vault_quota_bytes=40000)
    auth = config(tmp_path/"mail")
    return settings, auth, store


def browser(app, mail):
    result = Browser(app)
    assert login(result, onboard(result, mail)).status_code == 200
    return result


def call(browser, method, path, **kwargs):
    return browser.client.request(method, "/api/v1/vault" + path,
        headers={"Origin":"https://testserver","X-CSRF-Token": browser.csrf}, **kwargs)


def upload(browser, data, title="Synthetic letter", name="letter.png", **extra):
    metadata = {"title":title,"upload_id":str(uuid4()), **extra}
    return call(browser,"POST","/uploads",files={
        "metadata":(None,json.dumps(metadata)), "file":(name,data,"application/octet-stream"),
    })


def test_encrypted_vault_http_workflow(environment, caplog):
    settings, auth, store = environment
    app = create_app(settings, auth)
    owner, stranger = browser(app,auth.mail_directory), browser(app,auth.mail_directory)
    assert call(owner,"GET","/documents").json()["items"] == []
    assert owner.client.post("/api/v1/vault/folders",json={"name":"bad"}).status_code == 403
    root = call(owner,"POST","/folders",json={"name":"Study"}).json()["id"]
    child = call(owner,"POST","/folders",json={"name":"Records","parent_id":root}).json()["id"]
    assert call(owner,"PATCH","/folders/"+root,json={"name":"Study","parent_id":child}).status_code == 422
    assert call(stranger,"PATCH","/folders/"+root,json={"name":"Other"}).status_code == 404
    tag = call(owner,"POST","/tags",json={"name":"Synthetic tag"}).json()["id"]
    assert call(owner,"POST","/tags",json={"name":"synthetic TAG"}).status_code == 409
    assert upload(stranger,synthetic_png(),tags=[tag]).status_code == 404
    assert upload(stranger,synthetic_png(),folder_id=root).status_code == 404
    assert upload(owner,b"not PNG").status_code == 415
    assert upload(owner,b"x"*21000,name="over.txt").status_code == 413
    assert upload(owner,b"LifeVault synthetic reject",name="scan.txt").json()["detail"] == "scanner_detected"
    raw = synthetic_png()
    upload_id = str(uuid4())
    result = upload(owner,raw,folder_id=child,tags=[tag],upload_id=upload_id, description="synthetic confidential")
    assert result.status_code == 201, result.json()
    identifier, version = result.json()["id"], result.json()["version_id"]
    endpoint = "/documents/"+identifier
    item = call(owner,"GET",endpoint).json()
    assert item["description"] == "synthetic confidential" and item["folder_id"] == child
    assert item["tags"] == [tag] and item["encrypted"]
    assert item["insights"]["completeness"] == 25
    assert upload(owner,raw,upload_id=upload_id).json()["replayed"]
    assert upload(owner,raw).json()["detail"] == "duplicate_document"
    assert upload(stranger,raw).status_code == 201
    assert call(stranger,"GET",endpoint).status_code == 404
    assert call(stranger,"GET",endpoint+"/versions/"+version+"/preview").status_code == 404
    assert call(stranger,"GET",endpoint+"/versions/"+version+"/download").status_code == 404
    download = call(owner,"GET",endpoint+"/versions/"+version+"/download")
    assert download.status_code == 200 and download.content == raw and "no-store" in download.headers["cache-control"]
    assert download.headers["content-disposition"].startswith("attachment;")
    preview = call(owner,"GET",endpoint+"/versions/"+version+"/preview")
    assert preview.status_code == 200 and preview.content.startswith(b"\x89PNG")
    assert all((file.read_bytes()[:4] == b"LVDF") for file in store.objects.root.iterdir())
    assert not list(store.plaintext.iterdir())
    assert call(owner,"PATCH",endpoint,json={"title":"Renamed","folder_id":root,"tags":[tag]}).status_code == 204
    assert call(owner,"GET","/documents?search=renamed&tag="+tag).json()["items"][0]["id"] == identifier
    assert call(owner,"POST","/bulk",json={"ids":[identifier],"action":"favourite"}).json()["results"][0]["ok"]
    assert len(call(owner,"GET","/documents?view=favourites").json()["items"]) == 1
    assert call(owner,"DELETE","/tags/"+tag).status_code == 409
    new = upload(owner,b"Second synthetic version",name="letter.txt",target_document_id=identifier,duplicate="copy")
    assert new.status_code == 201, new.json()
    history = call(owner,"GET",endpoint).json()["versions"]
    assert [v["number"] for v in history] == [2,1]
    assert call(owner,"GET",endpoint+"/versions/"+version+"/download").content == raw
    restored = call(owner,"POST",endpoint+"/versions/"+version+"/restore?upload_id="+str(uuid4()))
    assert restored.status_code == 201, restored.json()
    assert len(call(owner,"GET",endpoint).json()["versions"]) == 3
    assert call(owner,"POST","/bulk",json={"ids":[identifier],"action":"trash"}).json()["results"][0]["ok"]
    assert call(owner,"GET",endpoint+"/versions/"+version+"/download").status_code == 404
    assert len(call(owner,"GET","/documents?view=trash").json()["items"]) == 1
    assert call(owner,"POST","/bulk",json={"ids":[identifier],"action":"restore"}).json()["results"][0]["ok"]
    assert call(owner,"GET","/statistics").json()["used"] > len(raw)
    assert call(owner,"POST","/bulk",json={"ids":[identifier],"action":"trash"}).json()["results"][0]["ok"]
    assert not call(owner,"POST","/bulk",json={"ids":[identifier],"action":"purge"}).json()["results"][0]["ok"]
    purged = call(owner,"POST","/bulk",json={"ids":[identifier],"action":"purge","confirmed":True}).json()["results"][0]
    assert purged["ok"] and purged["cleanup_pending"] == 0
    assert call(owner,"GET","/statistics").json()["used"] == 0
    assert "synthetic confidential" not in caplog.text


def test_pdf_preview_and_required_scanner(environment, monkeypatch):
    settings, auth, _ = environment
    app = create_app(settings, auth)
    owner = browser(app, auth.mail_directory)
    file = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=400)
    writer.write(file)
    response = upload(owner,file.getvalue(),name="synthetic.pdf")
    assert response.status_code == 201, response.json()
    identifier, version = response.json()["id"], response.json()["version_id"]
    preview = call(owner,"GET",f"/documents/{identifier}/versions/{version}/preview")
    assert preview.status_code == 200 and preview.content.startswith(b"\x89PNG")
    settings.vault_test_scanner = False
    assert upload(owner,b"text",name="paper.txt").json()["detail"] == "vault_recovery_required"
    settings.vault_live_uploads = True
    assert upload(owner,b"text",name="paper.txt").json()["detail"] == "vault_recovery_required"
    assert call(owner,"GET","/catalog").json()["upload_status"] == "recovery_pending"
    monkeypatch.setattr("app.services.documents.activation.recovery_verified", lambda keys: True)
    assert call(owner,"GET","/catalog").json()["upload_status"] == "scanner_unavailable"
    blocked = upload(owner,b"text",name="paper.txt")
    assert blocked.status_code == 503 and blocked.json()["detail"] == "scanner_unavailable"


def test_synthetic_upload_download_timings(environment):
    settings, auth, _ = environment
    settings.vault_max_file_bytes = 12 * 1024 * 1024
    settings.vault_quota_bytes = 20 * 1024 * 1024
    owner = browser(create_app(settings, auth), auth.mail_directory)
    for size in (1024, 1024 * 1024, 10 * 1024 * 1024):
        data = b"s" * size
        start = perf_counter()
        response = upload(owner, data, name="benchmark.txt", duplicate="copy")
        upload_ms = (perf_counter() - start) * 1000
        assert response.status_code == 201, response.json()
        ids = response.json()
        start = perf_counter()
        download = call(owner, "GET", f"/documents/{ids['id']}/versions/{ids['version_id']}/download")
        download_ms = (perf_counter() - start) * 1000
        assert download.content == data
        print(f"Vault benchmark {size} bytes upload {upload_ms:.1f} ms download {download_ms:.1f} ms")
