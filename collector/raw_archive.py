"""Which raw files go in the month's public archive: python raw_archive.py NAT CACHE OUT -> OUT/files.txt and OUT/national-raw-manifest.json"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from national import PUBLISHED_RAW  # noqa: E402


def pick(sources, cache):
    return [s['file'] for k, s in sources.items() if k in PUBLISHED_RAW and s.get('file') and os.path.basename(s['file']) == s['file'] and os.path.exists(os.path.join(cache, s['file']))]


if __name__ == '__main__':
    nat, cache, out = sys.argv[1:4]
    with open(os.path.join(nat, 'meta.json'), encoding='utf-8') as fh:
        src = json.load(fh)['sources']
    with open(os.path.join(out, 'files.txt'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.writelines(f + '\n' for f in pick(src, cache))
    with open(os.path.join(out, 'national-raw-manifest.json'), 'w', encoding='utf-8') as fh:
        json.dump({k: dict(v, raw_published=k in PUBLISHED_RAW) if 'file' in v else v for k, v in src.items()}, fh, indent=1)
