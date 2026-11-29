#!/usr/bin/env python3
"""Make a corrected copy of a raw-archive release asset without some files, and prove nothing else changed.

Raw snapshots are never edited: a file is either kept byte-for-byte or left out whole. Used for privacy
suppressions (docs/PRIVACY-TAKEDOWN.md, step 6) and was used for the D1 correction of raw-2026-11-14.

    python collector/redact_release_asset.py ORIGINAL.tar.gz CORRECTED.tar.gz --drop 'archive/echo/2026-11-20/x.json' [--drop GLOB ...]
    python collector/redact_release_asset.py ORIGINAL.tar.gz CORRECTED.tar.gz --guard      # drop what check_public_archive blocks

Prints counts, paths and hashes only (never file contents). Exit 1 if verification fails.
Uploading the corrected asset and deleting the original are separate, manual steps (see the policy).
"""
import argparse
import fnmatch
import hashlib
import io
import json
import os
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_public_archive as chk  # noqa: E402


def sha_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''):
            h.update(b)
    return h.hexdigest()


def redact(src, dst, drop_globs=(), guard=False):
    def dropped(m, t):
        if not m.isfile():
            return False
        if any(fnmatch.fnmatch(m.name, g) for g in drop_globs):
            return True
        return guard and chk.problem(m.name, lambda: t.extractfile(m).read() if m.size <= chk.SCAN_LIMIT else None) is not None

    removed, kept = [], {}
    with tarfile.open(src, 'r:gz') as t, tarfile.open(dst, 'w:gz', format=tarfile.GNU_FORMAT) as o:
        for m in t:
            if dropped(m, t):
                removed.append(m.name)
                continue
            if m.isfile():
                d = t.extractfile(m).read()
                kept[m.name] = hashlib.sha256(d).hexdigest()
                o.addfile(m, io.BytesIO(d))
            else:
                o.addfile(m)
    seen = {}
    with tarfile.open(dst, 'r:gz') as t:
        for m in t:
            if m.isfile():
                seen[m.name] = hashlib.sha256(t.extractfile(m).read()).hexdigest()
    return {'original': os.path.basename(src), 'original_sha256': sha_file(src), 'original_bytes': os.path.getsize(src),
            'corrected': os.path.basename(dst), 'corrected_sha256': sha_file(dst), 'corrected_bytes': os.path.getsize(dst),
            'removed_files': len(removed), 'removed_paths': removed, 'kept_files': len(kept),
            'kept_identical': seen == kept, 'guard_findings_after': len(chk.check_tar(dst))}


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('original'); ap.add_argument('corrected')
    ap.add_argument('--drop', action='append', default=[], help='archive path or glob to leave out (repeatable)')
    ap.add_argument('--guard', action='store_true', help='also leave out everything check_public_archive.py blocks')
    a = ap.parse_args(argv)
    if not a.drop and not a.guard:
        ap.error('nothing to drop: give --drop and/or --guard')
    r = redact(a.original, a.corrected, a.drop, a.guard)
    print(json.dumps(r, indent=1))
    ok = r['kept_identical'] and r['removed_files'] > 0 and (not a.guard or r['guard_findings_after'] == 0)
    print('VERIFIED: only the listed files were removed; every other file is byte-identical.' if ok else 'NOT VERIFIED: do not upload.')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
