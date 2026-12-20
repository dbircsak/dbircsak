"""Create a side-by-side audit of cookbook drafts and cached sources."""
import argparse
import html
import json
import re
import tempfile
from pathlib import Path
import collect_recipes as app
from render_recipes import render, review_notes


def temperatures(text, include_explicit=True):
    pattern = r"(?i)(?:preheat|heat)\s+(?:the\s+)?oven\s+(?:to\s+)?(\d{3})\s*(?:\u00b0|\u00ba|degrees?)?\s*(?:f(?:ahrenheit)?)?"
    explicit_fahrenheit = r"(?i)\b(\d{3})\s*(?:\u00b0|\u00ba|degrees?\s*)?\s*f(?:ahrenheit)?\b"
    found = set(re.findall(pattern, text))
    if include_explicit:
        found.update(re.findall(explicit_fahrenheit, text))
    return found


def export_json(root, drafts, records, all_recipes, offset, limit):
    """Export cached source evidence and the same recipe data used by the PDF."""
    with tempfile.TemporaryDirectory() as directory:
        rendered = Path(directory) / "cookbook.json"
        render(root, rendered, output_format="json")
        data = json.loads(rendered.read_text(encoding="utf-8"))
    cookbook = {r["recipe_id"]: r for section in data["sections"] for r in section["recipes"]}
    selected = [d for d in drafts if all_recipes or review_notes(d)]
    total = len(selected)
    selected = selected[offset:offset + limit if limit is not None else None]
    results = []
    for draft in selected:
        rid = draft["recipe_id"]
        record = records.get(rid)
        if record is None or rid not in cookbook:
            raise ValueError("Recipe missing from source records or rendered cookbook: " + rid)
        page_file = root / "pages" / (rid + ".json")
        page = app.read_json(page_file) if page_file.exists() else {}
        sources = [app.publisher_fields(item) for item in page.get("recipe_data", []) if isinstance(item, dict)]
        selected_source = max(range(len(sources)), key=lambda i: sum(bool(sources[i][k]) for k in ("ingredients", "directions")), default=None)
        warnings = list(review_notes(draft))
        if not page:
            warnings.append("Cached source page is missing.")
        if not sources:
            warnings.append("No structured source recipe found.")
        if len(sources) > 1:
            warnings.append("Multiple source recipes found; verify the selected recipe.")
        if selected_source is not None:
            for field in ("ingredients", "directions"):
                if not sources[selected_source][field]:
                    warnings.append("Selected source recipe has no " + field + ".")
        if not page.get("page_text"):
            warnings.append("Cached page text is unavailable; source evidence may be incomplete.")
        if page.get("text_truncated"):
            warnings.append("Cached page text was truncated.")
        results.append({"recipe_id": rid, "source_url": record.get("final_url") or record.get("source_url", ""),
                        "source": {"cache_file": str(page_file) if page_file.exists() else None,
                                   "page_title": page.get("page_title"), "page_text": page.get("page_text", ""),
                                   "text_truncated": page.get("text_truncated"), "status": page.get("status"),
                                   "candidates": sources, "selected_candidate_index": selected_source},
                        "cookbook": cookbook[rid], "warnings": warnings})
    target = root / "recipe_comparisons.json"
    result = {"schema_version": 1, "total_matching": total, "offset": offset,
              "count": len(results), "recipes": results}
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    print(f"Exported {len(results)} of {total} recipes to {target}.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path("cookbook_data"))
    parser.add_argument("--all", action="store_true", help="Compare all drafted recipes, not just those needing review.")
    parser.add_argument("--format", choices=("html", "json"), default="html")
    parser.add_argument("--offset", type=int, default=0, help="Skip this many matching recipes (JSON only).")
    parser.add_argument("--limit", type=int, help="Maximum number of matching recipes (JSON only).")
    args=parser.parse_args(); root=args.out
    if args.offset < 0 or (args.limit is not None and args.limit < 1):
        parser.error("--offset must be nonnegative and --limit must be positive")
    if args.format != "json" and (args.offset or args.limit is not None):
        parser.error("--offset and --limit require --format json")
    drafts=app.read_rows(root/"recipe_drafts.json")
    records={r["recipe_id"]:r for r in app.read_rows(root/"recipes.json")}
    if args.format == "json":
        export_json(root, drafts, records, args.all, args.offset, args.limit)
        return
    results=[]; unavailable=0; warnings=0
    for draft in drafts:
        draft_notes = review_notes(draft)
        if not args.all and not draft_notes: continue
        rid=draft["recipe_id"]; record=records.get(rid)
        if record is None: raise ValueError("Draft missing recipe record: "+rid)
        page_file=root/"pages"/(rid+".json")
        page=app.read_json(page_file) if page_file.exists() else {}
        sources=[app.publisher_fields(item) for item in page.get("recipe_data",[]) if isinstance(item,dict)]
        source=max(sources,key=lambda x:sum(bool(x[k]) for k in ("ingredients","directions")),default={})
        steps=source.get("directions",[])
        body=page.get("page_text","")
        checks=[]
        if not steps: checks.append("No structured source directions were found in the cached page.");unavailable+=1
        if len(sources)>1:checks.append("Multiple source recipes found. Check that the selected one matches.")
        missing=temperatures(body, include_explicit=False)-temperatures(" ".join(steps))-temperatures(" ".join(draft["directions"]))
        if missing: checks.append("Webpage text contains oven preheat temperature(s) absent from structured directions and draft: "+", ".join(sorted(missing))+". Check context.")
        checks.extend(draft_notes)
        if checks:warnings+=1
        esc=lambda x:html.escape(str(x))
        def ordered(items):return "<ol>"+"".join("<li>"+esc(x)+"</li>" for x in items)+"</ol>" if items else "<p>Not available.</p>"
        url=record.get("final_url") or record.get("source_url","")
        link='<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">Open original page</a>' if url.startswith(('https://','http://')) else ''
        note="<ul>"+"".join("<li>"+esc(x)+"</li>" for x in checks)+"</ul>" if checks else "<p>No automatic warning. Manual comparison is still required.</p>"
        excerpt="".join("<p>"+esc(body[max(0,m.start()-100):min(len(body),m.end()+100)])+"</p>" for m in list(re.finditer(r"(?i)(?:preheat|heat)\s+(?:the\s+)?oven",body))[:8])
        results.append('<section><h2>'+esc(draft.get("title") or record.get("title") or rid)+'</h2><p>'+link+' | ID '+esc(rid)+'</p><div class="warning">'+note+'</div><div class="compare"><div><h3>Cached source directions</h3>'+ordered(steps)+'</div><div><h3>Cookbook draft</h3>'+ordered(draft["directions"])+'</div></div><details><summary>Cached webpage preheat excerpts</summary>'+(excerpt or '<p>No preheat excerpt found.</p>')+'</details></section>')
    doc='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Recipe comparison</title><style>body{font:16px/1.5 system-ui;margin:2rem auto;max-width:100rem;padding:0 1rem}section{border-top:2px solid #bbb;padding:1rem 0}.compare{display:grid;grid-template-columns:1fr 1fr;gap:2rem}.warning{background:#fff5d5;padding:.3rem 1rem}li{margin:.4rem 0}@media(max-width:700px){.compare{display:block}}</style></head><body><h1>Recipe comparisons</h1><p>Side-by-side source and draft directions. Automated checks are prompts for manual review and do not prove correctness. Webpage excerpts may describe other recipes.</p>''' + "\n".join(results)+"</body></html>\n"
    target=root/"recipe_comparisons.html";tmp=target.with_name(target.name+".tmp");tmp.write_text(doc,encoding="utf-8");tmp.replace(target)
    print(f"Compared {len(results)} drafts. {warnings} have automatic warnings; {unavailable} lack structured source directions. Report: {target}")

if __name__=="__main__":main()
