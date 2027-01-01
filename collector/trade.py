"""The Federal Trade Commission's proposed consent orders with companies, last 10 years (no key needed).

    python collector/trade.py <nat> --cache <cache> [--drop-raw]

Runs after goods.py and before families.py. Writes
  <cache>/trade_rows.json.gz     one row per order and company, for the company pages
and a note in meta.json. The FTC's own site turns programs away. It has to publish every proposed consent order in the Federal Register so the
public can comment, and that has an API made for programs, so the orders come from there. Cases the FTC takes to court are not in it.
A notice gives no address, so an order only goes on a page that is the company's name alone. A name that could be a person's is never kept.
"""
import os, re, sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import epa_owners  # noqa: E402
import goods  # noqa: E402
import national as N  # noqa: E402
import osha as O  # noqa: E402

COLS = ['id', 'date', 'kind', 'name', 'docket', 'url']      # kind: A unfair competition, mergers included; U unfair or deceptive to customers
ALL_COLS = COLS + ['state', 'fips', 'viol', 'orders', 'compete', 'deceive']


def orders(rows):
    """The notices that are proposed orders, by their abstract's fixed words. [{id, date, kind, who, docket, url}]"""
    out = []
    for r in rows:
        a = re.sub(r'\s+', ' ', r.get('abstract') or '')
        if not re.search(r'consent agreement in this matter settles alleged violations|settles alleged violations of federal law', a, re.I):
            continue
        t = re.sub(r'\s+', ' ', r['title']).split(';')
        t = ';'.join(x for x in t if not re.search(r'\b(analysis|consent order|public comment)\b', x, re.I)).strip()
        t = re.sub(r',? (?:formerly|f/k/a|also|doing business|d/b/a|a corporation)\b.*$', '', re.sub(r'\([^)]*\)', '', t)).strip()
        out.append({'id': r['document_number'], 'date': r['publication_date'], 'kind': 'A' if re.search('unfair methods of competition', a, re.I) else 'U', 'who': goods.parties(re.sub(r'\s+', ' ', t)),
                    'docket': re.sub(r'^.*?(?=\b(?:\d{3}[ -]\d{4}|C-\d+|D?-?\d{4})\b)', '', (r.get('docket_ids') or [''])[0]) or None, 'url': r['html_url']})
    return out


# The notice's short title joins two names here; only the second is a legal name.
HALF = {'General Motors and OnStar, LLC': 'OnStar, LLC'}


def build(rows):
    """-> (company rows, stats)"""
    st, out = defaultdict(int), []
    for r in rows:
        if not goods.FIRST <= r['date'] <= N.TODAY:
            continue
        st['orders'] += 1
        st['compete' if r['kind'] == 'A' else 'deceive'] += 1
        names = {n for v in r['who'] if (n := epa_owners.company_name(N.clean(HALF.get(v, v))))}
        st['named'] += bool(names)
        for i, n in enumerate(sorted(names)):
            x = dict(r, id=f"{r['id']}-{i}", name=n, state='', fips=None, viol=1, orders=1, compete=int(r['kind'] == 'A'), deceive=int(r['kind'] == 'U'))
            out.append([x[k] for k in ALL_COLS])
    st['company_rows'], st['listed'] = len(out), 0
    return out, dict(st)


def fresh(cache, age):
    rows, src, p = goods.register('ftc_orders', cache, age, 'federal-trade-commission', 'consent', 100)
    out, st = build(orders(rows))
    st.update(first=goods.FIRST[:4], as_of=max(r[1] for r in out))
    if st['orders'] < 100 or st['named'] < st['orders'] * 0.4:
        raise RuntimeError(f'the FTC notices look incomplete: {st}')
    return {}, out, {}, st, {'ftc_orders': src}, [p]


def main(argv):
    cache = argv[argv.index('--cache') + 1]
    listed, out, counts, st, src, raw = O.fresh_or_last(fresh, cache, 'trade', ALL_COLS, COLS)
    O.publish(argv[1], cache, 'trade', 'tr', listed, out, counts, COLS, ALL_COLS, {'trade_total': 0}, src, st,
              'The FTC’s proposed consent orders, from the notices it must publish in the Federal Register. They give no address and are shown only on pages that are the company’s name alone.')
    if '--drop-raw' in argv:
        for p in raw:
            os.remove(p)
    N.log('FTC consent orders:', st)


if __name__ == '__main__':
    main(sys.argv)
