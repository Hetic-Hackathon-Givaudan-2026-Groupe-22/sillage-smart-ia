"""Verify SHA256 for the delivered Agent 1 source package."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parents[1]
MANIFEST=HERE/'MANIFEST_AGENT1_SHA256.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    m=json.loads(MANIFEST.read_text(encoding='utf-8'))
    for rel,expected in m['file_sha256'].items():
        p=HERE/rel
        if not p.is_file() or sha(p)!=expected:raise SystemExit(f'STOP bundle SHA: {rel}')
    print('AGENT1_BUNDLE_SHA_OK',len(m['file_sha256']),'files')
if __name__=='__main__':main()
