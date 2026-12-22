"""ArchivesSpace EAD export: invented resources shaped like the ArchivesSpace backend API."""
import json

import pytest

from ingest.archivesspace import export as aspace
from ingest.archivesspace.__main__ import main

EAD = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<ead xmlns="urn:isbn:1-931666-22-9"><eadheader><eadid>{eadid}</eadid></eadheader>'
    '<archdesc level="collection"><did><unittitle>{title}</unittitle></did></archdesc></ead>'
)


class FakeClient:
    def __init__(self, resources):
        self.resources = resources
        self.since = "unset"
        self.ead_calls = []

    def resource_ids(self, repo_id, modified_since=None):
        self.since = modified_since
        return list(self.resources)

    def resource(self, repo_id, rid):
        return self.resources[rid]

    def ead(self, repo_id, rid):
        self.ead_calls.append(rid)
        r = self.resources[rid]
        return EAD.format(eadid=r.get("ead_id", ""), title=r["title"]).encode()


def published(title, ead_id):
    return {"title": title, "publish": True, "suppressed": False, "ead_id": ead_id}


def test_exports_only_published_resources(tmp_path):
    client = FakeClient({
        1: published("Grassley Papers", "MsC-001"),
        2: {"title": "Draft", "publish": False, "suppressed": False, "ead_id": "MsC-002"},
        3: {"title": "Suppressed", "publish": True, "suppressed": True, "ead_id": "MsC-003"},
    })
    result = aspace.export(client, 2, tmp_path)
    assert result.exported == {"MsC-001": "MsC-001.xml"}
    assert client.ead_calls == [1]  # unpublished EAD is never even requested
    assert (tmp_path / "MsC-001.xml").read_bytes().startswith(b"<?xml")
    assert len(result.skipped) == 2


def test_skips_resource_without_ead_id_and_duplicates(tmp_path):
    client = FakeClient({
        1: published("No id", ""),
        2: published("First", "UA 01/02"),
        3: published("Second", "UA 01/02"),
    })
    result = aspace.export(client, 2, tmp_path)
    assert result.exported == {"UA 01/02": "UA_01_02.xml"}
    assert any("no EAD ID" in s for s in result.skipped)
    assert any("already used" in s for s in result.skipped)
    assert any("spaces or symbols" in w for w in result.warnings)


def test_full_run_withdraws_files_no_longer_published(tmp_path):
    aspace.export(FakeClient({1: published("A", "A-1"), 2: published("B", "B-1")}), 2, tmp_path)
    assert (tmp_path / "B-1.xml").exists()

    result = aspace.export(FakeClient({1: published("A", "A-1"),
                                       2: {"title": "B", "publish": False, "ead_id": "B-1"}}), 2, tmp_path)
    assert result.withdrawn == ["B-1"]
    assert not (tmp_path / "B-1.xml").exists()
    assert (tmp_path / aspace.WITHDRAWN).read_text() == "B-1\n"
    assert json.loads((tmp_path / aspace.MANIFEST).read_text()) == {"A-1": "A-1.xml"}


def test_withdrawn_lists_arclight_ids():
    assert aspace.solr_id(" MsC.001 ") == "MsC-001"


def test_full_run_withdraws_dotted_id_as_arclight_id(tmp_path):
    aspace.export(FakeClient({1: published("A", "MsC.001")}), 2, tmp_path)
    result = aspace.export(FakeClient({}), 2, tmp_path)
    assert result.withdrawn == ["MsC-001"]
    assert not (tmp_path / "MsC.001.xml").exists()


def test_incremental_run_keeps_other_files(tmp_path):
    aspace.export(FakeClient({1: published("A", "A-1"), 2: published("B", "B-1")}), 2, tmp_path)
    client = FakeClient({2: published("B, revised", "B-1")})
    result = aspace.export(client, 2, tmp_path, modified_since=1766400000)
    assert client.since == 1766400000
    assert result.withdrawn == []
    assert (tmp_path / "A-1.xml").exists()
    assert set(json.loads((tmp_path / aspace.MANIFEST).read_text())) == {"A-1", "B-1"}


def test_error_part_way_deletes_nothing(tmp_path):
    aspace.export(FakeClient({1: published("A", "A-1")}), 2, tmp_path)

    class Failing(FakeClient):
        def resource(self, repo_id, rid):
            raise aspace.ExportError("HTTP 500")

    with pytest.raises(aspace.ExportError):
        aspace.export(Failing({9: published("X", "X-1")}), 2, tmp_path)
    assert (tmp_path / "A-1.xml").exists()


def test_ead_id_from_xml_handles_bad_input():
    assert aspace.ead_id_from_xml(b"not xml") is None
    assert aspace.ead_id_from_xml(b"<ead><eadheader><eadid> X-1 </eadid></eadheader></ead>") == "X-1"


class FakeResponse:
    def __init__(self, status, payload=None, content=b""):
        self.status_code = status
        self._payload = payload
        self.content = content

    def json(self):
        return self._payload


class FakeSession:
    """Records calls; the first resources request answers 412 (expired session)."""

    def __init__(self):
        self.logins = 0
        self.gets = []

    def post(self, url, data=None, timeout=None):
        assert url == "https://aspace.example.edu/api/users/reader/login"
        assert data == {"password": "secret"}
        self.logins += 1
        return FakeResponse(200, {"session": f"token-{self.logins}"})

    def get(self, url, params=None, headers=None, timeout=None):
        self.gets.append((url, params, headers["X-ArchivesSpace-Session"]))
        if len(self.gets) == 1:
            return FakeResponse(412)
        return FakeResponse(200, [5, 7])


def test_client_logs_in_again_when_the_session_expires():
    session = FakeSession()
    client = aspace.ArchivesSpaceClient("https://aspace.example.edu/api/", "reader", "secret", session=session)
    assert client.resource_ids(2, modified_since=100) == [5, 7]
    assert session.logins == 2
    url, params, token = session.gets[-1]
    assert url == "https://aspace.example.edu/api/repositories/2/resources"
    assert params == {"all_ids": "true", "modified_since": "100"}
    assert token == "token-2"


def test_cli_requires_credentials_from_the_environment(tmp_path, monkeypatch, capsys):
    for name in ("ASPACE_API_URL", "ASPACE_USERNAME", "ASPACE_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    assert main(["--out", str(tmp_path)]) == 2
    assert "ASPACE_PASSWORD" in capsys.readouterr().err
