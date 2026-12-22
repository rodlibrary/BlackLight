"""Digital assets in S3: MODS CSV batches checked by the metadata kit, then indexed."""
import shutil

import pytest

from ingest import cli, s3assets
from ingest.config import load_config
from tests.conftest import FakeSolr

ENV = {"PRESERVICA_BASE_URL": "https://pv.example.com", "PRESERVICA_OAI_URL": "https://pv.example.com/OAI-PMH",
       "PRESERVICA_USERNAME": "svc", "PRESERVICA_PASSWORD": "pw", "MEDIA_BASE_URL": "https://media.example.edu/"}


@pytest.fixture
def cfg(root, monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)
    return load_config(root / "config.example.yaml")


def test_good_batch_indexes_public_rows_only(cfg):
    solr = FakeSolr()
    summary = cli.run_assets(cfg, solr=solr)
    ids = set(solr.docs)
    assert summary["indexed"] == len(ids) == 3          # the restricted row is skipped
    assert "uni-ms123-0004" not in ids
    photo = solr.docs["uni-ms123-0002"]
    assert photo["source_ssi"] == "digital_assets"
    assert photo["media_type_ssi"] == "image"
    assert photo["media_url_ssi"] == "https://media.example.edu/good/uni-ms123-0002_access.jpg"
    oral = solr.docs["uni-ms123-0003"]
    assert oral["captions_url_ssi"].endswith("/good/uni-ms123-0003.vtt")
    assert "Okafor, Grace" in oral["creator_ssim"]      # name roles stay out of the facet
    assert "Okafor" in oral["full_text_teim"][0]                     # transcript text is searchable
    assert oral["full_text_url_ssi"].endswith("/good/uni-ms123-0003.vtt")   # and downloadable
    minutes = solr.docs["uni-ms123-0001"]
    assert minutes["full_text_url_ssi"] == "https://media.example.edu/good/uni-ms123-0001.txt"
    assert "full_text_url_ssi" not in photo                          # no OCR, no link


def test_vtt_text_keeps_only_cue_text(root):
    text = s3assets.vtt_text(root / "metadata-kit/samples/good/files/uni-ms123-0003.vtt")
    assert "-->" not in text and "WEBVTT" not in text and text.strip()


def test_invalid_batch_is_not_indexed(cfg, root, tmp_path):
    shutil.copytree(root / "metadata-kit/samples/bad", tmp_path / "bad")
    cfg["digital_assets"]["batches"] = [str(tmp_path / "bad/batch.csv")]
    solr = FakeSolr()
    with pytest.raises(s3assets.BatchInvalid):
        cli.run_assets(cfg, solr=solr)
    assert solr.docs == {}


def test_assets_sweep_leaves_preservica_records_alone(cfg):
    solr = FakeSolr([{"id": "preservica-x", "source_ssi": "preservica", "ingest_run_ssi": "old"},
                     {"id": "gone-item", "source_ssi": "digital_assets", "ingest_run_ssi": "old"}])
    cfg["digital_assets"]["max_delete_fraction"] = 1.0
    cli.run_assets(cfg, solr=solr)
    assert "preservica-x" in solr.docs and "gone-item" not in solr.docs


def test_missing_section(cfg):
    cfg["digital_assets"] = None
    with pytest.raises(ValueError):
        cli.run_assets(cfg, solr=FakeSolr())
