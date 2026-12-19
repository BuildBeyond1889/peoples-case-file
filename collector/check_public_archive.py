#!/usr/bin/env python3
"""Fail if raw files that must not be public would be published (Kentucky SOS pages, EPA contact files, held sources).

Everything under archive/ goes into a public GitHub release. Kentucky SOS profile and officer pages
must never be in it (D1 correction, 2026-11-28): only their SHA-256 is recorded, in manifest.json.

Checks a .tar.gz (the real release asset) or a directory, by path AND by content, so a page saved
under another source name or file name is still caught. Prints counts and paths only, never contents.

    python collector/check_public_archive.py raw-2026-12-01.tar.gz    # exit 1 if anything is found
"""
import os
import re
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import privacy  # noqa: E402
import source_holds  # noqa: E402  (D9 source holds)

WITHHELD_DIRS = {'ky-sos'}
# Strings that only appear in pages served by the Kentucky SOS business search.
MARKERS = (b'sosbes.sos.ky.gov', b'BusSearchNProfile', b'web.sos.ky.gov')
# Field names that only appear in raw EPA contact records (SDWIS WATER_SYSTEM, TRI tri_facility, SDWA download).
CONTACT_MARKERS = (b'"email_addr"', b'"admin_name"', b'"asgn_public_contact', b'ADMIN_NAME,', b',EMAIL_ADDR')
PAGE_NAME = re.compile(r'^profile-\d+(-[^/]+)?\.html?$', re.I)   # profile-<ctr>.html, profile-<ctr>-<button>.html
SCAN_LIMIT = 50_000_000   # bytes; larger files are bulk agency downloads


def problem(path, read):
    """Return a reason string if this archive member must not be published, else None."""
    parts = path.replace('\\', '/').split('/')
    base = parts[-1]
    if base == 'manifest.json':
        return None   # provenance only (URL, time, SHA-256); allowed
    if WITHHELD_DIRS & set(parts):
        return 'file under a withheld source folder'
    if len(parts) >= 3 and parts[0] == 'archive' and (why := source_holds.archive_reason(parts[1])):
        return why                                       # D9: raw file of a source on hold
    if len(parts) >= 4 and parts[0] == 'archive' and (why := privacy.archive_withheld(parts[1], base)):
        return why                                       # D6: raw file covered by a privacy suppression
    if PAGE_NAME.match(base):
        return 'file named like a Kentucky SOS profile/officer page'
    data = read()
    if data is not None and any(m in data for m in MARKERS):
        return 'content from the Kentucky SOS business search'
    if data is not None and any(m in data for m in CONTACT_MARKERS):
        return 'content with named EPA contact fields'
    if data is not None and any(d.encode() in data for x in source_holds.load() for d in x.get('hosts', [])):
        return 'content from a source on hold'
    return None


def check_tar(path):
    found = []
    with tarfile.open(path, 'r:*') as t:
        for m in t:
            if not m.isfile():
                continue
            read = lambda: t.extractfile(m).read() if m.size <= SCAN_LIMIT else None
            why = problem(m.name, read)
            if why:
                found.append((m.name, why))
    return found


def check_dir(root):
    found = []
    for d, _, files in os.walk(root):
        for f in files:
            p = os.path.join(d, f)
            def read(p=p):
                return open(p, 'rb').read() if os.path.getsize(p) <= SCAN_LIMIT else None
            why = problem(os.path.relpath(p, os.path.dirname(root)), read)
            if why:
                found.append((os.path.relpath(p, os.path.dirname(root)).replace('\\', '/'), why))
    return found


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    bad = []
    for target in argv:
        bad += check_dir(target) if os.path.isdir(target) else check_tar(target)
    if bad:
        for p, why in bad[:50]:
            print(('' if os.environ.get('TPC_TEST') else '::error ') + f'title=Public archive blocked::{p}: {why}')
        print(f'BLOCKED: {len(bad)} file(s) that must not be published were found in {", ".join(argv)}. '
              'Nothing was uploaded. See collector/check_public_archive.py.')
        return 1
    print(f'Public archive check passed: no withheld raw files in {", ".join(argv)}.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
