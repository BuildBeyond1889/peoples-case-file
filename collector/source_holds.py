#!/usr/bin/env python3
"""Source holds: sources TPC has stopped using while their terms are reviewed (decision D9).

For every ACTIVE hold in site/records/source-holds.json:
- the collector makes no request to the held hosts (install_guard() blocks them for all of urllib);
- archive() writes no raw bytes for the held source (archive_reason());
- public data files carry nothing derived from it (scrub(); check() fails the build if anything is left);
- check_public_archive.py refuses release tarballs that contain its raw files.

Nothing here deletes source files. Lifting a hold = set its status to "lifted" and add a history line.
"""
import json
import os
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOLDS = os.path.join(ROOT, 'site', 'records', 'source-holds.json')
ACTIVE = {'active'}


class HeldSourceError(RuntimeError):
    """A request to a host whose source is on hold."""


_CACHE = {}


def load(path=None):
    path = path or HOLDS
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        return []
    if key not in _CACHE:
        items = json.load(open(path, encoding='utf-8')).get('items', [])
        _CACHE.clear()
        _CACHE[key] = [h for h in items if h.get('status') in ACTIVE]
    return list(_CACHE[key])


def _host(url):
    return (urllib.parse.urlsplit(url).hostname or '').lower()


def hold_for_url(url, holds=None):
    h = _host(url)
    for x in load() if holds is None else holds:
        if any(h == d or h.endswith('.' + d) for d in x.get('hosts', [])):
            return x
    return None


def hold_for_source(source, holds=None):
    for x in load() if holds is None else holds:
        if x.get('source') == source:
            return x
    return None


def archive_reason(source, holds=None):
    x = hold_for_source(source, holds)
    return f'source on hold ({x["id"]}); raw bytes not kept in the public archive' if x else None


class _Guard(urllib.request.BaseHandler):
    handler_order = 100     # before the real HTTP handlers

    def __init__(self, holds):
        self.holds = holds

    def _check(self, req):
        x = hold_for_url(req.full_url, self.holds)
        if x:
            raise HeldSourceError(f'{_host(req.full_url)} is on hold ({x["id"]}); request not sent')
        return req

    http_request = https_request = _check


def install_guard(holds=None):
    """Block every urllib request to a held host for the rest of this process."""
    holds = load() if holds is None else holds
    if holds:
        urllib.request.install_opener(urllib.request.build_opener(_Guard(holds)))
    return holds


# ---------------------------------------------------------------- public data ----
def _mentions(value, holds):
    if not isinstance(value, str):
        return False
    v = value.lower()
    return any(d in v for x in holds for d in x.get('hosts', [])) or any(f'archive/{x["source"]}/' in v for x in holds)


def _derived(node, holds):
    """True if a dict record comes from a held source (its source id, URL or archive path)."""
    src = node.get('source')
    if isinstance(src, str) and src in {x['source'] for x in holds}:
        return True
    return any(_mentions(node.get(k), holds) for k in ('url', 'path', 'href', 'link'))


def scrub(data, holds=None):
    """Remove held-source material from parsed public JSON in place. Returns the number of records removed or blanked."""
    holds = load() if holds is None else holds
    if not holds:
        return 0
    n = [0]

    def walk(node):
        if isinstance(node, list):
            keep = []
            for x in node:
                if isinstance(x, dict) and _derived(x, holds):
                    n[0] += 1
                    continue
                walk(x)
                keep.append(x)
            node[:] = keep
        elif isinstance(node, dict):
            for k, v in list(node.items()):
                if isinstance(v, dict) and _derived(v, holds):
                    node[k] = None          # e.g. an area's "source" block pointing at the held portal
                    n[0] += 1
                elif _mentions(v, holds):
                    node[k] = None
                    n[0] += 1
                else:
                    walk(v)

    walk(data)
    return n[0]


def scrub_file(data, holds=None):
    """scrub() plus a neutral hold note on any comment-alert area that lost held material. Returns count."""
    holds = load() if holds is None else holds
    if not holds:
        return 0
    n = 0
    areas = data.get('areas') if isinstance(data, dict) else None
    if isinstance(areas, dict):
        for a in areas.values():
            if isinstance(a, dict) and problems(a, holds):
                x = next((h for h in holds if problems(a, [h])), holds[0])
                n += scrub(a, holds)
                a.update({'hold': {'id': x['id'], 'note': x.get('public_note', 'Paused while the source terms are reviewed.')},
                          'items': [], 'source': None})
                a.pop('error', None)
    return n + scrub(data, holds)


def problems(data, holds=None):
    """Strings naming what is left (no record values)."""
    holds = load() if holds is None else holds
    if not holds:
        return []
    left = []

    def walk(node, path):
        if isinstance(node, dict):
            if _derived(node, holds):
                left.append(path or '/')
                return
            for k, v in node.items():
                walk(v, f'{path}/{k}')
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f'{path}[{i}]')
        elif _mentions(node, holds):
            left.append(path or '/')

    walk(data, '')
    return left
