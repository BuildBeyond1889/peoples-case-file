#!/usr/bin/env python3
"""Gzip the national layer's county, company and search files for the published site (GitHub Pages allows 1 GB).

    python collector/pack_nat.py NAT_DIR

Runs last, after check_national.py has read the plain files. Nothing is trimmed: X.json becomes X.json.gz with the
same bytes inside, and the browser unpacks it (site/nat.js). meta.json and counties.json stay plain; meta.json gets
"gz": true, which tells the page to ask for the .gz names. The nat-data release keeps the plain files.
"""
import concurrent.futures as cf, gzip, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sections import SUBS  # noqa: E402


def pack_file(p):
    with open(p, 'rb') as f:
        raw = f.read()
    z = gzip.compress(raw, 9, mtime=0)          # mtime=0: the same data always gives the same file
    if gzip.decompress(z) != raw:
        raise RuntimeError(f'{os.path.basename(p)}: did not survive compression')
    with open(p + '.gz', 'wb') as f:
        f.write(z)
    os.remove(p)
    return len(raw), len(z)


def pack(nat):
    files = [os.path.join(nat, 'search.json'), os.path.join(nat, 'links.json'), os.path.join(nat, 'names.json'), os.path.join(nat, 'cty.json')]
    for d in ('c', *SUBS.values(), 'fam', 'eco', 'wp', 'ws'):
        d = os.path.join(nat, d)
        if os.path.isdir(d):
            files += [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith('.json')]
    files = [p for p in files if os.path.exists(p)]
    with cf.ThreadPoolExecutor(os.cpu_count() or 2) as ex:       # zlib releases the GIL
        sizes = list(ex.map(pack_file, files))
    mp = os.path.join(nat, 'meta.json')
    with open(mp, encoding='utf-8') as f:
        meta = json.load(f)
    meta['gz'] = True                                            # written last: only when every file is packed
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, separators=(',', ':'))
    return len(files), sum(a for a, _ in sizes), sum(b for _, b in sizes)


if __name__ == '__main__':
    n, a, b = pack(sys.argv[1])
    print(f'packed {n:,} files: {a / 1e6:.1f} MB -> {b / 1e6:.1f} MB')
