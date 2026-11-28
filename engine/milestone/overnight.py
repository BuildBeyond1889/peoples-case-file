r"""Overnight run (Nov 28 2026): priority ECHO, EPA cases, FRS affiliations, state registries, repairs, audit, milestone backup.
Keeps Windows from idle-sleeping while it runs. Log: D:\pcf-data\engine\overnight.log"""
import ctypes, json, os, sqlite3, subprocess, sys, time
REPO = sys.argv[1]
WORK = os.environ['TPC_STORE']            # working copy on the internal SSD
HOME = r'D:\pcf-data\engine\tpc.sqlite'  # home copy on D:
LOG = r'D:\pcf-data\engine\overnight.log'
ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)      # ES_CONTINUOUS | ES_SYSTEM_REQUIRED


def say(*a):
    with open(LOG, 'a', encoding='utf-8') as f:
        print(time.strftime('%H:%M:%S'), *a, file=f, flush=True)


def step(*args):
    say('START', ' '.join(args))
    t = time.time()
    with open(LOG, 'a', encoding='utf-8') as f:
        rc = subprocess.call([sys.executable, '-u', '-X', 'faulthandler', '-m', 'engine', *args], cwd=REPO, stdout=f, stderr=subprocess.STDOUT)
    say('END', ' '.join(args), 'exit=%s' % rc, '%ds' % (time.time() - t))
    return rc



step('ingest', 'echo-priority', '--no-backup')
step('ingest', 'epa-cases', '--no-backup')
step('ingest', 'frs-affiliations', '--no-backup')
step('ingest', 'echo', '--no-backup')        # the rest of the ~1.5M ECHO facilities (re-seeing priority ones is harmless)

sys.path.insert(0, REPO)
from engine.store import Store  # noqa: E402
st = Store(WORK)
n_dates = 0
for col in ('start', 'end', 'observed'):
    n_dates += st.db.execute(f"UPDATE OR IGNORE relationship SET {col}=NULL WHERE {col}=''").rowcount
    st.db.execute(f"DELETE FROM relationship WHERE {col}=''")       # left only where the NULL version already exists
loops = [r[0] for r in st.db.execute('SELECT id, subject, object FROM relationship') if st.canonical(r[1]) == st.canonical(r[2])]
st.db.executemany('DELETE FROM relationship WHERE id=?', [(i,) for i in loops])
st.audit('repair', {'empty_dates_to_null': n_dates, 'self_edges_removed': len(loops), 'example_ids': loops[:20],
                    'why': "unknown dates were stored as '' by the older MSHA source; MSHA lists some operators as their own controller"})
st.commit()
st.db.close()
say('repairs', json.dumps({'empty_dates_to_null': n_dates, 'self_edges_removed': len(loops)}))

step('audit', '--repro')

Q = ['entity', 'identifier', 'relationship', 'record', 'link', 'candidate', 'fact', 'audit']


def copy_to(src_path, dst_path):
    if os.path.exists(dst_path):
        os.replace(dst_path, dst_path + '.old')
    for x in ('-wal', '-shm'):
        if os.path.exists(dst_path + x):
            os.remove(dst_path + x)
    s, d = sqlite3.connect(src_path, timeout=300), sqlite3.connect(dst_path)
    s.backup(d)
    live = {t: s.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in Q}
    d.close(); s.close()
    r = sqlite3.connect(f'file:{dst_path}?mode=ro', uri=True)
    got = {t: r.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0] for t in Q}
    ic = r.execute('PRAGMA integrity_check').fetchone()[0]
    r.close()
    ok = ic == 'ok' and got == live
    say('copied', src_path, '->', dst_path, os.path.getsize(dst_path), 'integrity', ic, 'counts match', got == live, json.dumps(got))
    if ok and os.path.exists(dst_path + '.old'):
        os.remove(dst_path + '.old')
    return ok


os.makedirs(r'D:\pcf-data\engine\milestones', exist_ok=True)
if copy_to(WORK, HOME):                                                                     # finished store back home on D:
    copy_to(HOME, r'D:\pcf-data\engine\milestones\engine-v1.0-corporate-identity.sqlite')   # milestone backup, restore-checked
else:
    say('COPY BACK FAILED: the working copy stays at', WORK, '- previous home copy kept as .old')

step('state-import', 'NY', 'OR', 'CT', 'TX')
say('ALL DONE')
