"""Agreement between two members, and between each member and the automatic labels.

    python agreement.py labels_Lama.csv labels_Samar.csv

Each member file is the CSV from the labelling page (or saved by Claude from the page's database).
"""
import csv
import sys

CODES = ['missed_conflict', 'false_alarm', 'invalid_move', 'moved_without_conflict', 'new_conflict', 'false_termination']


def read(name):
    with open(name, newline='') as f:
        return {r['item']: {c: int(r[c]) for c in CODES} for r in csv.DictReader(f)}


def kappa(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (float('nan') if pe == 1 else (po - pe) / (1 - pe)), po


auto = read('automatic_labels_paper_codebook.csv')
a, b = read(sys.argv[1]), read(sys.argv[2])
items = sorted(set(a) & set(b) & set(auto), key=int)
print(f'{len(items)} runs labelled by both members')
for title, x, y in [(f'{sys.argv[1]} vs {sys.argv[2]}', a, b), (f'{sys.argv[1]} vs automatic', a, auto),
                    (f'{sys.argv[2]} vs automatic', b, auto)]:
    print(f'\n{title}\n{"label":24} agreement  kappa')
    for c in CODES:
        k, po = kappa([x[i][c] for i in items], [y[i][c] for i in items])
        print(f'{c:24} {100 * po:6.0f}%   {k:5.2f}')
