"""Validate package bytes against packaged immutable manifest. No ML dependencies."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent.parent
manifest=json.loads((HERE/'MANIFEST_RELEASE_SHA256.json').read_text(encoding='utf-8'))
for item in manifest['files']:
 p=HERE/item['path']
 if not p.is_file():raise SystemExit('MISSING '+item['path'])
 digest=hashlib.sha256(p.read_bytes()).hexdigest()
 if digest!=item['sha256']:raise SystemExit('HASH MISMATCH '+item['path'])
print('M3_RELEASE_STATIC_SHA_OK files='+str(len(manifest['files'])))
