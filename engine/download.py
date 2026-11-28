"""Resumable bulk downloads.

Each file goes to <name>.part first (resumed with an HTTP Range request when the server allows it), is
checked as a valid zip, hashed (SHA-256), then renamed. A manifest.json next to the files records URL,
size, hash and time. An interrupted run restarts where it stopped; a finished file is never fetched twice.
"""
import datetime as dt
import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import zipfile

UA = 'PeoplesCase engine (public-interest research)'


def _manifest(folder):
    p = os.path.join(folder, 'manifest.json')
    if os.path.exists(p):
        with open(p, encoding='utf-8') as fh:
            return json.load(fh)
    return {}


def _save_manifest(folder, m):
    p = os.path.join(folder, 'manifest.json')
    with open(p + '.tmp', 'w', encoding='utf-8') as fh:
        json.dump(m, fh, indent=1)
    os.replace(p + '.tmp', p)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def fetch(url, folder, tries=6, log=print, opener=urllib.request.urlopen):
    os.makedirs(folder, exist_ok=True)
    name = url.rsplit('/', 1)[-1]
    dest = os.path.join(folder, name)
    man = _manifest(folder)
    if name in man and os.path.exists(dest):
        return dest                                       # already complete
    part = dest + '.part'
    for attempt in range(tries):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        headers = {'User-Agent': UA}
        if have:
            headers['Range'] = f'bytes={have}-'
        try:
            with opener(urllib.request.Request(url, headers=headers), timeout=120) as r:
                status = getattr(r, 'status', 200)
                mode = 'ab' if have and status == 206 else 'wb'    # server ignored Range -> start over
                with open(part, mode) as fh:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        fh.write(chunk)
            if name.endswith('.zip'):
                with zipfile.ZipFile(part) as z:
                    z.infolist()                          # raises if truncated / not a zip
            digest = sha256(part)
            os.replace(part, dest)
            man[name] = {'url': url, 'bytes': os.path.getsize(dest), 'sha256': digest,
                         'downloaded': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
            _save_manifest(folder, man)
            log(f'downloaded {name} ({man[name]["bytes"] // (1 << 20)} MB)')
            return dest
        except zipfile.BadZipFile:
            log(f'{name}: incomplete or corrupt zip, retrying from scratch')
            os.remove(part)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            log(f'{name}: HTTP {e.code}, retry {attempt + 1}')
            time.sleep(15 * (attempt + 1))
        except OSError as e:
            log(f'{name}: {e!r}, retry {attempt + 1} (resuming)')
            time.sleep(15 * (attempt + 1))
    raise RuntimeError(f'could not download {url}')
