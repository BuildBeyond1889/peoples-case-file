#!/usr/bin/env python3
"""Weekly home run: update the code, collect SEC public companies, publish to the repo's sec-data branch.

    python home/run.py              full run, then publish
    python home/run.py --limit 25   quick test, publishes too (marked test_run in meta.json)
    python home/run.py --no-publish collect only

Data stays out of the main branch: sec-data is a single-commit branch replaced every run.
The daily site build (build.yml) copies it into site/sec/.
"""
import configparser, gzip, json, os, shutil, subprocess, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REMOTE = 'https://github.com/BuildBeyond1889/peoples-case-file.git'


def git(*a, cwd=REPO, check=True):
    print('> git', ' '.join(a), flush=True)
    return subprocess.run(['git', *a], cwd=cwd, check=check)


def readable(b, gz):
    try:
        json.loads(gzip.decompress(b) if gz else b)
        return True
    except (ValueError, OSError, EOFError):
        return False


def repair(pub):
    """Every data file must be readable before it is published: one blank file stops every build of the site (Dec 27, 2026).
    A bad one is put back as last published; if that is bad too, it is left out. -> (put back, left out)"""
    back, out = [], []
    for d, _, files in os.walk(os.path.join(pub, 'sec')):
        for n in files:
            p = os.path.join(d, n)
            if n.endswith('.part'):
                os.remove(p)
            if not n.endswith(('.json', '.json.gz')):
                continue
            with open(p, 'rb') as fh:
                if readable(fh.read(), n.endswith('.gz')):
                    continue
            rel = os.path.relpath(p, pub).replace(os.sep, '/')
            old = subprocess.run(['git', 'show', 'HEAD:' + rel], cwd=pub, capture_output=True)
            if old.returncode == 0 and readable(old.stdout, n.endswith('.gz')):
                with open(p, 'wb') as fh:
                    fh.write(old.stdout)
                back.append(rel)
            else:
                os.remove(p)
                out.append(rel)
    return back, out


def main():
    args = sys.argv[1:]
    git('pull', '--ff-only', check=False)
    r = subprocess.run([sys.executable, os.path.join(REPO, 'home', 'sec_national.py'), *[a for a in args if a != '--no-publish']])
    if r.returncode:
        sys.exit('Collector stopped with an error - see the log in the data folder. Nothing was published.')
    subprocess.run([sys.executable, os.path.join(REPO, 'home', 'form_d.py')])   # private fundraising; if it fails, the last result stays
    subprocess.run([sys.executable, os.path.join(REPO, 'home', 'sec_cases.py')])   # the SEC's case lists; the same
    if '--no-publish' in args:
        return
    pub = os.path.join(os.path.dirname(REPO), 'publish')   # next to repo\ on C:; git could not write on the D: drive
    if not os.path.isdir(os.path.join(pub, '.git')):
        git('init', '-q', cwd=pub)
        git('remote', 'add', 'origin', REMOTE, cwd=pub)
    # commit as the public handle only, never the PC owner's name
    git('config', 'user.name', 'BuildBeyond1889', cwd=pub)
    git('config', 'user.email', 'BuildBeyond1889@users.noreply.github.com', cwd=pub)
    git('config', 'core.autocrlf', 'false', cwd=pub)
    open(os.path.join(pub, 'README.md'), 'w').write('Data branch: SEC public-company records built by home/sec_national.py. Replaced every run. Code lives on main.\n')
    back, out = repair(pub)
    print(f'Unreadable files: {len(back)} put back as last published, {len(out)} left out', *back, *out, flush=True)
    if subprocess.run(['git', 'rev-parse', '--verify', '-q', 'HEAD'], cwd=pub, capture_output=True).returncode == 0:
        git('checkout', '-q', '--orphan', 'next', cwd=pub)
    git('add', '-A', cwd=pub)
    git('commit', '-q', '-m', 'SEC public companies (home run)', cwd=pub)
    git('branch', '-M', 'sec-data', cwd=pub)
    git('push', '-f', 'origin', 'sec-data', cwd=pub)
    git('gc', '--prune=now', '-q', cwd=pub, check=False)
    print('\nPublished. The site picks it up at the next daily build (09:17 UTC), or run the build by hand on GitHub.')


if __name__ == '__main__':
    main()
