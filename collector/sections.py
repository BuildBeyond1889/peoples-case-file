"""The kinds of record that have their own county files and can be on any company page. One line here wires a new one in.

name: (folder of county files, letter for the search filter, start of its source keys in meta.json)
The order is the order on a page. site/nat.js has the same list (SECT).
"""
SECT = {
    'osha': ('os', 'O', ('osha_',)),                # workplace inspections (collector/osha.py)
    'wage': ('wh', 'W', ('whd',)),                  # wage and hour cases (wage.py)
    'care': ('nh', 'H', ('nh_',)),                  # nursing homes (homes.py)
    'nuke': ('nu', 'N', ('nrc_', 'eia860')),        # nuclear plants and enforcement (nuclear.py)
    'well': ('we', 'G', ('wells_',)),               # oil and gas wells (wells.py)
    'plant': ('pp', 'P', ('eia860', 'egrid')),      # power plants (plants.py)
    'pipe': ('pi', 'L', ('phmsa_',)),               # pipelines (pipelines.py)
    'rail': ('rr', 'R', ('fra_',)),                 # railroads (rail.py)
    'truck': ('tk', 'U', ('fmcsa_',)),              # trucks and buses (truck.py)
    'labor': ('lb', 'J', ('nlrb',)),                # unfair labor charges (labor.py)
    'health': ('hs', 'X', ('hc_',)),                # hospitals, home health agencies, hospices (health.py)
    'recall': ('fd', 'F', ('fda_',)),               # FDA recalls and warning letters (recalls.py)
    'goods': ('gd', 'I', ('cpsc', 'nhtsa')),        # consumer product and car recalls, product safety penalties (goods.py)
    'trade': ('tr', 'Q', ('ftc_',)),               # FTC consent orders (trade.py)
    'state': ('se', 'a', ('state_',)),             # environmental orders by state agencies (stateorders.py). The capital letters are used up
    'seccase': ('sc', 'c', ('seccase_',)),         # SEC cases naming a company (seccases.py)
    'meat': ('mp', 'b', ('fsis_',)),               # meat, poultry and egg plants (meat.py)
    'bank': ('bk', 'Z', ('fdic', 'occ', 'fed', 'cfpb_')),   # banks, orders against them, complaint totals (banks.py)
    'ban': ('bn', 'D', ('oig', 'sam')),            # companies barred from federal work or health programs (banned.py)
    'nonprofit': ('np', 'Y', ('irs_',)),           # nonprofits' tax returns (nonprofits.py)
    'raise': ('fr', 'V', ('sec_formd',)),          # private fundraising (raises.py)
    'court': ('ct', 'S', ('fjc',)),                # federal lawsuits against companies (courts.py)
}
FIRST = ('osha', 'wage', 'care', 'nuke', 'well', 'plant', 'pipe')      # these have their own columns in the search files; later ones are counts after the letters
LATER = tuple(k for k in SECT if k not in FIRST)
SUBS = {k: v[0] for k, v in SECT.items()}


def sources(meta, sect):
    return {k: v for k, v in meta['sources'].items() if k.startswith(SECT[sect][2])}
