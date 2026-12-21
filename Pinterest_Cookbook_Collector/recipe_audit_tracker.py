"""Initialize and summarize the local manual recipe audit tracker."""
import argparse
import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path


ROOT = Path('cookbook_data')
TRACKER = ROOT / 'recipe_audit_tracker.json'
PILOT = 'cookbook_data/recipe_audit_pilot_manual.md'
BATCH = 'cookbook_data/recipe_audit_batch_001.md'

# These entries summarize the existing manual reports; the reports contain evidence.
SEED = {
    'd2ee9c307e672e36': (PILOT, [('fixed', 'high', 'Restore ingredient component headings and identify optional icing.', 'Headings and optional directions added; rendered output and tests checked.')]),
    '8aa73967fd40ab21': (PILOT, [('fixed', 'low', 'Remove orphaned lemon juice footnote marker.', 'Removed the marker in the ingredient correction.')]),
    '8f9e602ab1b50005': (PILOT, [('needs_evidence', 'medium', 'Cached page text unavailable; check original page and notes.', '')]),
    '8386db98229c63ac': (PILOT, [('needs_evidence', 'medium', 'Cached page text unavailable; check original page and notes.', '')]),
    '2c490efd0b2ef27d': (PILOT, []),
    'ab292ef4338f5e7a': (BATCH, [('needs_evidence', 'high', 'Refrigerator storage duration requires reliable recipe-specific guidance.', '')]),
    'e18152db982a4558': (BATCH, [('needs_evidence', 'high', 'Adapted pressure-cooker method needs testing and appliance guidance.', '')]),
    'd1d32e3e875b0348': (BATCH, [('needs_evidence', 'high', 'Adapted pressure-cooker method needs testing.', ''), ('needs_evidence', 'medium', 'Resolve conflicting beef piece sizes in source.', ''), ('open', 'low', 'Correct comma splice in first direction.', '')]),
    '6996384d26e82c46': (BATCH, [('needs_evidence', 'medium', 'Test a workable split between marinade and reserved clean sauce.', ''), ('open', 'medium', 'Review whether to specify a safe chicken internal temperature.', '')]),
    '23f34c5288871075': (BATCH, [('open', 'medium', 'Add vegetable and dressing ingredient headings.', ''), ('needs_evidence', 'medium', 'Verify whether source intended balsamic vinaigrette or vinegar.', '')]),
    'c5afc68f6602389d': (BATCH, [('open', 'medium', 'Clarify additional starter feeding ingredients.', ''), ('open', 'medium', 'Clarify elapsed time includes overnight periods.', '')]),
    '368a370608766fd7': (BATCH, [('needs_evidence', 'medium', 'Verify unusual source Bundt pan capacity.', ''), ('open', 'low', 'Check and correct doubled food-coloring bullet if present.', '')]),
    'db8ae31434a834ab': (BATCH, [('needs_evidence', 'medium', 'Source microwave power is unspecified.', ''), ('open', 'low', 'Label optional topping ingredient group.', '')]),
    '89eee9468e7af64c': (BATCH, [('needs_evidence', 'medium', 'Verify conflicting metric and ounce quantities in source.', '')]),
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def context(root):
    drafts = {r['recipe_id']: r for r in read(root / 'recipe_drafts.json')}
    standardized = {r['recipe_id']: r for r in read(root / 'standardized_recipes.json')}
    return drafts, standardized


def fingerprints(root, rid, drafts, standardized):
    page = root / 'pages' / (rid + '.json')
    return {'recipe_inputs_sha256': digest({'draft': drafts[rid], 'standardized': standardized[rid]}),
            'source_page_sha256': hashlib.sha256(page.read_bytes()).hexdigest() if page.exists() else None}


def initialize(root, target):
    if target.exists():
        raise FileExistsError('Tracker already exists; refusing to overwrite: ' + str(target))
    drafts, standardized = context(root)
    missing = set(drafts) - set(standardized)
    if missing or set(SEED) - set(drafts):
        raise ValueError('Recipe data does not contain all tracker entries: ' + str(sorted(missing | (set(SEED) - set(drafts)))))
    recipes = []
    for rid, draft in drafts.items():
        record = standardized[rid]
        row = {'recipe_id': rid, 'title': draft.get('title') or record.get('title', ''),
               'review_status': 'not_reviewed', 'reports': [], 'baseline': None, 'findings': []}
        if rid in SEED:
            report, issues = SEED[rid]
            row.update(review_status='reviewed', reports=[report],
                       baseline={'captured_at': str(date.today()),
                                 'provenance': 'Captured during tracker setup after the review; not a historical review-time snapshot.',
                                 **fingerprints(root, rid, drafts, standardized)})
            for index, (status, priority, summary, resolution) in enumerate(issues, 1):
                row['findings'].append({'id': rid + '-' + str(index), 'status': status,
                                        'priority': priority, 'summary': summary,
                                        'evidence_report': report, 'resolution': resolution})
        recipes.append(row)
    data = {'schema_version': 1, 'created_at': str(date.today()),
            'baseline_renderer_sha256': hashlib.sha256(Path('render_recipes.py').read_bytes()).hexdigest(),
            'recipes': recipes}
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Created tracker:', target)


def summarize(root, target):
    tracker = read(target)
    drafts, standardized = context(root)
    rows = tracker['recipes']
    tracked = {r['recipe_id'] for r in rows}
    print('Recipes:', len(rows))
    print('Review statuses:', dict(Counter(r['review_status'] for r in rows)))
    print('Finding statuses:', dict(Counter(f['status'] for r in rows for f in r['findings'])))
    new_ids, removed = set(drafts) - tracked, tracked - set(drafts)
    changed, source_changed, missing = [], [], []
    for row in rows:
        rid, baseline = row['recipe_id'], row.get('baseline')
        if rid not in drafts or rid not in standardized:
            missing.append(rid)
        elif baseline:
            current = fingerprints(root, rid, drafts, standardized)
            if current['recipe_inputs_sha256'] != baseline['recipe_inputs_sha256']:
                changed.append(rid)
            if current['source_page_sha256'] != baseline['source_page_sha256']:
                source_changed.append(rid)
    renderer = hashlib.sha256(Path('render_recipes.py').read_bytes()).hexdigest()
    print('Reviewed recipes with changed inputs:', ', '.join(changed) or 'none')
    print('Reviewed recipes with changed source page:', ', '.join(source_changed) or 'none')
    print('Renderer changed since baseline:', renderer != tracker['baseline_renderer_sha256'])
    print('New recipe IDs:', ', '.join(sorted(new_ids)) or 'none')
    print('Removed or missing recipe IDs:', ', '.join(sorted(set(missing) | removed)) or 'none')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('init', 'status'))
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--tracker', type=Path, default=TRACKER)
    args = parser.parse_args()
    if args.command == 'init':
        initialize(args.root, args.tracker)
    else:
        summarize(args.root, args.tracker)


if __name__ == '__main__':
    main()
