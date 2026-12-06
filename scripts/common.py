"""Shared paths and deterministic JSON output for the data build."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
DATA = DOCS / 'data'
NATURAL = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/'
FAO = 'https://bulks-faostat.fao.org/production/'
WB = 'https://api.worldbank.org/v2/'
MOFA = 'https://www.mofa.go.jp/mofaj/area/'


def arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument('raw', type=Path, help='Directory created by fetch.py')
    parser.add_argument('--date', required=True, help='Actual retrieval date, YYYY-MM-DD')
    return parser.parse_args()


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n')


def fingerprint(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def source(source_id, publisher, title, url, date, license_name, **kwargs):
    return dict(sourceId=source_id, publisher=publisher, title=title, url=url,
                retrievedAt=date, dataYear=None, license=license_name, **kwargs)
