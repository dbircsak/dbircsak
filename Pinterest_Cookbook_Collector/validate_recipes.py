"""Cookbook screening tool. Python 3.9+, standard library only."""
import argparse
import csv
import json
import re
from pathlib import Path
from collections import Counter, defaultdict
from difflib import SequenceMatcher

RANK = {'VERIFY': 1, 'MINOR': 2, 'MAJOR': 3, 'CRITICAL': 4}

def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+', s.lower()))

def minutes(s):
    s = str(s).lower().strip()
    if not re.fullmatch(r'(?:\d+\s*(?:hours?|hrs?|h|minutes?|mins?|m)\s*)+', s):
        return None
    return sum(int(n)*(60 if u.startswith('h') else 1) for n,u in re.findall(r'(\d+)\s*(hours?|hrs?|h|minutes?|mins?|m)',s))

def parts(r):
    if 'text' not in r:
        return r.get('ingredients') or [], r.get('directions') or []
    text = r['text']
    before, sep, after = text.partition('Directions:')
    return re.findall(r'^-\s+(.+)$',before,re.M), re.findall(r'^\d+\.\s+(.+)$',after.split('Note:')[0],re.M)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('-o','--output',type=Path)
    a=p.parse_args()
    data=json.loads(a.input.read_text(encoding='utf-8-sig'))
    out=a.output or a.input.parent/(a.input.stem+'_validation')
    out.mkdir(parents=True,exist_ok=True)
    issues=[]; summaries=[]; flagged=[]; seen=defaultdict(dict)
    records=[(s['name'],r) for s in data['sections'] for r in s['recipes']]
    for i,(section,r) in enumerate(records,1):
        title=r.get('title',''); rid=r.get('recipe_id',''); start=len(issues)
        def flag(category,severity,problem,action):
            issues.append(dict(number=i,recipe_id=rid,title=title,section=section,category=category,severity=severity,problem=problem,recommended_action=action))
        ing,steps=parts(r); directions=' '.join(steps); body=' '.join(ing+steps)
        if not title: flag('Recipe completeness','MAJOR','Missing title','Supply title.')
        for name,values in [('ingredients',ing),('directions',steps)]:
            if not values: flag('Recipe completeness','MAJOR',f'Missing {name}',f'Recover {name} from source.')
        if not r.get('servings') and not re.search(r'(?im)^(yield|serves):',r.get('text','')):
            flag('Yield','VERIFY','No stated yield','Confirm yield if available.')
        for field in ['prep_time','cook_time','total_time']:
            if field in r and not r[field]: flag('Recipe completeness','MINOR',f'Missing {field}','Confirm time if available.')
        prep,cook,total=[minutes(r.get(k,'')) for k in ['prep_time','cook_time','total_time']]
        if None not in (prep,cook,total) and total+2<prep+cook:
            flag('Internal contradictions','VERIFY','Total time shorter than prep plus cook time','Check whether steps overlap or times are incorrect.')
        if cook==0 and re.search(r'\b(bake|roast|simmer|fry)\b',directions,re.I):
            flag('Cooking times','VERIFY','Zero cook time but cooking directions exist','Confirm cook time.')
        for m in re.finditer(r'(?<![\d.])(\d{1,4})\s*(?:°\s*)?(F|C)\b',directions,re.I):
            n=int(m[1]); f=n if m[2].upper()=='F' else n*9/5+32
            if f>600 or f<0: flag('Cooking temperatures','VERIFY',f'Unusual temperature: {m[0]}','Check units, context and intended temperature.')
        for m in re.finditer(r'(\d+)\s*(?:°\s*)?F\s*\(\s*(\d+)\s*(?:°\s*)?C\s*\)',directions,re.I):
            if abs(int(m[1])-(int(m[2])*9/5+32))>12: flag('Internal contradictions','MAJOR',f'Inconsistent conversion: {m[0]}','Verify intended temperature.')
        if re.search(r'\b(?:bake|roast)\b',directions,re.I) and not re.search(r'\d+\s*(?:°\s*)?(?:[FC]\b|degrees\b)',directions,re.I):
            flag('Cooking temperatures','VERIFY','Baking or roasting without explicit temperature units','Confirm oven setting and units.')
        for line in ing:
            if re.search(r'\b\d+\s*/\s*0\b',line): flag('Ingredient quantities','MAJOR',line,'Correct invalid fraction.')
            if re.search(r'\b(?:[2-9]|\d{2,})\s*(?:tbsp|tablespoons?)\s+(?:of\s+)?baking soda\b',line,re.I): flag('Ingredient proportions','VERIFY',line,'Check leavening relative to batch size.')
            if '*' in line or re.search(r'\bsee (?:notes?|below|above)\b',line,re.I): flag('Recipe completeness','VERIFY',line,'Check whether referenced notes are included.')
        for line,count in Counter(norm(x) for x in ing).items():
            if count>1: flag('Ingredient quantities','VERIFY',f'Repeated ingredient line: {line}','Check whether separate components intentionally use the same quantity.')
        if re.search(r'\bsee (?:notes?|above|below|original recipe)\b',directions,re.I): flag('Recipe completeness','VERIFY','Directions refer to other material','Ensure referenced material is included.')
        # Small vocabulary only: flags are heuristic, not proof of omissions.
        for word in ['butter','flour','eggs','milk','vanilla','baking powder','baking soda','cornstarch','yeast','cinnamon','garlic','sugar','salt']:
            pat=r'\b'+re.escape(word)+r'\b'; listed=bool(re.search(pat,' '.join(ing),re.I)); used=bool(re.search(pat,directions,re.I))
            if used and not listed and word not in ('butter','flour','salt','sugar'):
                flag('Missing ingredients','VERIFY',f'Directions mention {word} but exact term not found in ingredients','Check synonyms, optional additions and ingredient list.')
        if re.search(r'\b(?:raw chicken|raw turkey)\b',body,re.I) and not re.search(r'165\s*°?\s*F|74\s*°?\s*C',directions,re.I): flag('Food safety','VERIFY','Raw poultry mentioned without explicit safe internal temperature','Check cooking guidance; poultry should reach 165 F.')
        if re.search(r'\b(?:thaw|defrost)\b.{0,50}\b(?:counter|room temperature)\b',directions,re.I): flag('Food safety','VERIFY','Possible room-temperature thawing','Check whether food requires refrigerated thawing.')
        if re.search(r'\b(?:bake|roast)\b',directions,re.I) and not re.search(r'\b(?:pan|dish|sheet|skillet|tin|tray|rack|pot|ovenproof|ramekin|mold)\b',directions,re.I): flag('Equipment','VERIFY','No obvious baking vessel mentioned','Check whether equipment needs specifying.')
        for kind,key in [('title',norm(title)),('recipe_id',rid),('source_url',r.get('source_url','').split('?')[0].rstrip('/'))]:
            if key:
                if key in seen[kind]: flag('Recipe completeness','VERIFY',f'Repeated {kind}; first recipe #{seen[kind][key]}','Compare recipes before removing duplicates.')
                else: seen[kind][key]=i
        own=issues[start:]; status=max((x['severity'] for x in own),key=RANK.get,default='NO FLAGS')
        summaries.append(dict(number=i,recipe_id=rid,title=title,section=section,status=status,warning_count=len(own)))
        if own: flagged.append(dict(number=i,section=section,recipe=r,warnings=own))
    def write_csv(name,rows,fields):
        with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    write_csv('recipe_validation.csv',issues,['number','recipe_id','title','section','category','severity','problem','recommended_action'])
    write_csv('recipe_summary.csv',summaries,['number','recipe_id','title','section','status','warning_count'])
    (out/'flagged_recipes.json').write_text(json.dumps(flagged,ensure_ascii=False,indent=2),encoding='utf-8')
    report=[f'Recipes: {len(records)}',f'Flagged recipes: {len(flagged)}',f'Total warnings: {len(issues)}','', 'Recipe statuses:']+[f'{k}: {v}' for k,v in Counter(x['status'] for x in summaries).items()]+['','Warnings by category:']+[f'{k}: {v}' for k,v in Counter(x['category'] for x in issues).most_common()]+['','NO FLAGS does not mean verified correct. This is heuristic screening, not culinary or food safety certification. Unused ingredients, full ratios, preparation and realistic yields require manual review.']
    (out/'validation_summary.txt').write_text('\n'.join(report)+'\n',encoding='utf-8')
    print('\n'.join(report));print(f'\nReports: {out.resolve()}')

if __name__=='__main__':
    main()
