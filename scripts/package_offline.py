"""Generate a content-versioned, integrity-checked Service Worker asset list."""
import hashlib
import json
from common import DOCS, fingerprint

files = []
for path in sorted(DOCS.rglob('*')):
    if path.is_file() and path.name not in {'.nojekyll', 'sw-assets.js'}:
        files.append(dict(path='./'+path.relative_to(DOCS).as_posix(), sha256=fingerprint(path)))
canonical = json.dumps(files, separators=(',',':')).encode()
digest = hashlib.sha256(canonical).hexdigest()[:24]
(DOCS/'sw-assets.js').write_text(f'self.PACKAGE = {json.dumps(dict(version=digest,files=files),separators=(",",":"))};\n')
print(f'{digest}: {len(files)} offline files')
