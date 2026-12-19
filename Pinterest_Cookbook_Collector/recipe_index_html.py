"""Create an alphabetical local HTML index of saved recipe sources."""
import argparse
import html
import json
from pathlib import Path
from urllib.parse import urlsplit


def safe_url(value):
    try:
        u = urlsplit(value or "")
        if u.scheme.lower() in ("http", "https") and u.hostname and not u.username and not u.password:
            return value
    except ValueError:
        pass
    return ""


def render(records):
    rows = []
    for r in sorted(records, key=lambda x: (str(x.get("title") or "Untitled").casefold(), str(x.get("recipe_id", "")))):
        title = html.escape(str(r.get("title") or "Untitled"))
        url = safe_url(r.get("final_url")) or safe_url(r.get("source_url"))
        link = f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{title}</a>' if url else title + ' (link unavailable)'
        status = html.escape(str(r.get("status") or "unknown").replace("_", " "))
        rows.append(f'<li>{link} <span class="status">({status})</span></li>')
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Recipe source index</title><style>body{font:1rem/1.6 system-ui,sans-serif;max-width:55rem;margin:2rem auto;padding:0 1rem}li{padding:.15rem 0}.status{color:#555;font-size:.85em}a{color:#174f88}</style></head>
<body><h1>Recipe source index</h1><p>""" + str(len(records)) + """ saved entries, including those that need review or could not be downloaded.</p><ol>
""" + "\n".join(rows) + """
</ol></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("cookbook_data"))
    parser.add_argument("--file", type=Path)
    args = parser.parse_args()
    records = json.loads((args.out / "recipes.json").read_text(encoding="utf-8-sig"))
    target = args.file or args.out / "recipe_sources.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(render(records), encoding="utf-8")
    tmp.replace(target)
    print(f"Created {target} with {len(records)} saved entries.")

if __name__ == "__main__":
    main()
