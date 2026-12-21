RECIPE SOURCE INDEX
    python recipe_index_html.py
Open cookbook_data/recipe_sources.html in a browser. It lists all saved
entries alphabetically and links to their original pages. The status shows
whether an entry was extracted, needs review or failed to download.

BACK UP THE COOKBOOK
From Git Bash, run:
    bash backup_cookbook.sh
This creates and verifies a ZIP in backups/. It includes cookbook data,
selected original images, source pages, personal review files, scripts, saved
manual imports, and existing PDFs. Copy the ZIP outside the project folder.
Use --output /path/to/backup.zip for a specific destination; existing ZIPs are
never overwritten. Git metadata, Python environments and caches, browser
profiles, credentials, temporary files, and symbolic links are excluded.
To restore, extract the ZIP into a new empty folder. Reinstall Python and the
required packages if needed. COOKBOOK_BACKUP_INFO.json in the ZIP lists files,
sizes and hashes. This backup does not include files outside the project.

GENERATE THE COOKBOOK PDF
Install the PDF dependencies once:
    python -m pip install -r requirements-pdf.txt
Build the current cookbook, including a contents page, subcategories, source
credits, QR codes and recipe review notes:
    python create_cookbook_pdf.py
The command displays progress while preparing images and recipes, laying out
PDF pages, and building the separate picture lookup. Multiple cookbook layout
passes are normal because the table of contents needs final page numbers.
The main cookbook uses 0.55-inch side margins, 0.5-inch top/bottom margins,
and 10-point recipe text with tighter spacing to keep the book compact.
The output is cookbook_data/cookbook.pdf. It is rebuilt from the current
drafts, not from an older JSON snapshot. To choose an output path, use
--file path/to/cookbook.pdf. Use --no-qr to omit QR codes. Family recipes are
excluded by default; add --include-family to place their unedited text first.
The cover artwork is assets/cookbook_cover.png. To generate just a one-page
cover preview without rebuilding the cookbook, run:
    python create_cover_preview.py
The cover uses an available Arial or DejaVu Sans font for exact verse text.
The PDF places a centered 3 x 2.25-inch crop to the right of the ingredients
for recipes with candidate photos. If multiple candidates exist, the first sorted file is used. Originals
are not modified; use --no-photos to omit photos from recipe pages.
To compare cropped and uncropped photo layouts in a small separate PDF, run
    python create_photo_sample.py
This creates cookbook_data/cookbook_photo_sample.pdf without changing the
main cookbook or the original image files.
To compare the current colors with accent-colored directions and review notes:
    python create_color_sample.py
This creates cookbook_data/cookbook_color_sample.pdf without rebuilding the
full cookbook.
A separate cookbook_picture_lookup.pdf groups recipes with readable pictures
by category and subcategory, then alphabetically within each subcategory. It
contains thumbnails, alternating left/right source QR codes and matching cookbook page numbers. Both
PDFs are regenerated together. Use --images path/to/images to scan a different
image directory, or --lookup-file to choose the lookup PDF's output path.
Lookup thumbnails fit inside the same 1.05-inch square as the QR codes.

COOKBOOK DATA IN GIT
Add cookbook_data/recipe_drafts.json, ignored_recipes.json, pages/ and, if
present, summaries/ to Git to preserve drafts and cached source records.
Also include cookbook_data/family_recipes.txt to preserve the family section.
These source records may include publisher text, URLs and board metadata;
review them before sharing the repository. Downloaded images, image selection
history, personal review notes and generated reports remain local, so back
them up separately if needed.

After a fresh clone, rebuild the generated data offline:
    python collect_recipes.py export
    python collect_recipes.py standardize
    python collect_recipes.py prepare-ai
    python render_recipes.py
For a plain text version instead, run
    python render_recipes.py --format text
This writes cookbook_data/cookbook_recipes.txt. Text includes source URLs but
cannot embed QR images; the family text remains unchanged.
For structured JSON grouped by section, run
    python render_recipes.py --format json
This writes cookbook_data/cookbook_recipes.json. Family recipe text is kept
unchanged; source URLs are included for the other recipes.
    python render_recipes.py --needs-review
    python compare_recipes.py --all

COMPARE RECIPE DRAFTS WITH SAVED SOURCES
    python compare_recipes.py
This creates cookbook_data/recipe_comparisons.html for drafts needing review.
To include every drafted recipe instead, run
    python compare_recipes.py --all
Both commands replace the same comparison report.

TRACK RECIPE AUDITS
    python recipe_audit_tracker.py status
The master ledger is cookbook_data/recipe_audit_tracker.json. It tracks each
recipe, findings, resolutions, links to the detailed reports, and fingerprints
for reviewed recipes. Its initial fingerprints were captured after the pilot
and first batch, so they are not historical proof of the exact reviewed input.
The status command flags changed recipe inputs, source pages, renderer code,
and added or removed IDs; investigate changes before relying on prior reviews.
Keep the ledger and linked batch reports with the cookbook backup.

To export source evidence and the final rendered cookbook recipes as JSON:
    python compare_recipes.py --all --format json
This writes cookbook_data/recipe_comparisons.json. It includes all structured
source recipe candidates, the selected candidate index, cached page text,
warnings, and the same rendered recipe data used to build the PDF. Cached page
text is extracted from HTML and may be missing or truncated; it is not the
original HTML. Multiple candidates and incomplete sources require review.
The export is audit input, not an automatic verification of recipe accuracy.
Use --offset 0 --limit 25 to export a subset; each run replaces the JSON file.
Without --all, only drafts already needing review are exported.

PREPARE AN AI AUDIT PILOT
    python compare_recipes.py --all --format json
    python prepare_recipe_audit.py
This prepares cookbook_data/recipe_audit_pilot.jsonl for the OpenAI Batch API,
selecting up to 25 reproducible examples from recipes with and without source
warnings. It does not submit requests, estimate token costs, or generate a
review report. The file contains publisher text and must be treated accordingly.
Use --output to select a new path; existing files are not overwritten. Review
the pilot and API costs before submission. An audit runner and result processing
are not yet implemented.

PREPARE PICTURES FOR THE COOKBOOK
To inventory candidate image dimensions and estimate print resolution, run
    python inventory_images.py
The reports in cookbook_data/image_inventory include CSV and JSON details,
summary statistics, and a list of cookbook recipes without a matched image.
PPI estimates assume a cropped 4:3 print box. Images are not modified.
Install Pillow with python -m pip install --user Pillow, then run
    python prepare_images.py
This creates 1200 x 900 JPEG copies in cookbook_data/prepared_images,
center-cropped to 4:3. Originals are kept in candidate_images. Check
image_report.json for upscaled or failed images and review the crops.
Run it after choosing images. Previously generated images are not removed
when you delete a candidate, so remove unwanted prepared files manually.

COLLECT PICTURE CANDIDATES
    python collect_images.py --limit 5 --workers 5
    python collect_images.py --workers 5
The collector prioritizes recipe images, filters common site graphics and
selects up to 12 candidate groups per recipe. Use --max-images 20 to change
the limit, or --max-images 3 to download fewer candidates. The reference
count includes page URLs that are filtered or grouped; it is not the number
of downloads. Manually saved local image files are also considered. Previously
downloaded files remain available; none are deleted by the new filtering.
Look in cookbook_data/candidate_images. Delete unwanted files in each recipe
folder. The image_candidates.json manifest prevents deleted candidates from
being recreated on rerun. Ctrl+C stops queued work and waits for active
requests to finish. Run the same command to resume. Failed image URLs are
recorded and not retried automatically. The collector uses cached image URLs and images
referenced by saved HTML in manual_imports. Some websites block downloads.
Image source and reuse rights must be checked before publishing a cookbook.

GENERATE READABLE MARKDOWN RECIPES
Install the QR code generator once:
    python -m pip install segno
    python render_recipes.py
For only flagged recipes, run
    python render_recipes.py --needs-review
This creates cookbook_data/cookbook_recipes.md from standardized ingredients and saved drafts. Flagged recipes have a review
note at the bottom. Refresh standardized data with the standardize command
before rendering after collection changes. The generated file is replaced.
Each recipe with a valid web address includes a QR code linking to its source.
SVG images are saved in cookbook_data/recipe_qr_codes; keep that directory
alongside the Markdown file when moving or sharing the generated cookbook.
Use python render_recipes.py --no-qr to omit QR codes and skip Segno.
Family recipes are excluded by default. To include them at the front, add
--include-family to the render command. The saved family_recipes.txt is not
processed by AI or normalized to ASCII. Markdown adds headings; text includes
the source verbatim. The family section is excluded from review-only output.
Edit the source file directly only when you intend to change the family text.
Other recipes are grouped by meal type and sorted alphabetically within each
section. cookbook_data/recipe_sections.json maps recipe IDs to section names;
edit it to move a recipe. New unassigned recipes appear under Other until
assigned. The full cookbook contains a section table of contents.
recipe_subcategory_assignments.json assigns subcategories by recipe ID. Keep
its category consistent with recipe_sections.json when moving a recipe.

STANDARDIZE THE COOKBOOK OFFLINE
    python collect_recipes.py standardize
Run after changes to recipes.json. This rebuilds cookbook_data/standardized_recipes.json
from extracted recipes, keeping ingredient and direction order, attribution,
photo references and recipe IDs. Timing and measurements are formatted
without converting between systems. Unknown times stay blank. Numeric yields
are treated as servings. The original data and ai_input.json are unchanged.

PREPARE COMPACT RECIPES OFFLINE
    python collect_recipes.py prepare-ai
Run after updating recipes.json. This rebuilds cookbook_data/ai_input.json
for the extracted recipes only. Each record has a recipe ID, title,
ingredients and directions. Use the ID to look up attribution and timing
in recipes.json. Original files stay intact. The separate paid summarize
command still reads the original pages and does not use this compact file.

IGNORING RECIPES
cookbook_data/ignored_recipes.json is a list of objects with source_url and
an optional reason. Collection (including both retry modes), manual imports,
summaries and generated recipe reports skip matching source URLs. Matching
ignores HTTP versus HTTPS, trailing slashes and sharing parameter smid.
Original pins, cached pages and personal review entries remain available.
Remove an exclusion and rerun export to restore a cached entry.

IMPORT SAVED RECIPES
Save a failed recipe in Firefox as UTF-8 HTML (.htm or .html) directly
inside manual_imports. Run this from the project directory in Git Bash
    python collect_recipes.py import-html
This offline command matches the canonical URL to a single failed entry
and requires one structured recipe with ingredients and instructions.
Existing successful downloads and the original browser saves are preserved.
Manual imports retain extracted page text and its truncation status just like
downloaded pages. To recover text for earlier manual imports that omitted it:
    python collect_recipes.py import-html --backfill-text
Backfill only updates matching manual records with missing text when their
structured recipes still match; other cached records remain unchanged. Saved
page text can include information visible in a signed-in browser session, and
cached pages are included in cookbook backups and may be committed to Git.
Review browser saves before importing or sharing them.

WINDOWS CERTIFICATE SUPPORT
For missing issuer errors, install the optional Windows certificate helper
    python -m pip install --user truststore
Publisher and robots.txt requests retry once with Windows validation when
Python cannot find the issuer. Both checks require a valid certificate and
matching hostname. No API requests or global Python settings are changed.

JSON WORKFLOW IN GIT BASH
From the project directory, continue collecting the recovered candidate pins
    python collect_recipes.py collect --links likely_board_pins.json --workers 5
Five downloads can run at once by default. Use --workers 1 for sequential
downloads. The same setting applies to the publisher phase of collect_boards.py.
Requests to each hostname are serialized, including redirects and robots.txt.
Robots.txt redirects are followed for up to five hops. Redirected rules
apply to the original site. Loops and inaccessible policies stop the download.
Temporary connection errors and HTTP 502/503/504 can be retried twice.
Responses with Retry-After are left for a later manual retry.
Each finished page is saved immediately. Ctrl+C cancels queued jobs and waits
for active downloads. Rerun to resume or use export to refresh partial reports.
Run one collector per output folder at a time. To retry failed downloads
while skipping publisher HTTP 404/410 and getaddrinfo failed errors, run
    python collect_recipes.py collect --links likely_board_pins.json --retry-failed
Skipped pages remain in needs_review.json. To check them again with all
other failed downloads, replace --retry-failed with --retry-all-failed.
Both options also collect new URLs and skip successful downloads.
Before deduplication and download the collector removes known tracking
parameters including client_service_id, service_user_id, client_service_name
and supported_service_name. Other query fields such as recipe IDs are retained.
The list estimates membership. It excludes suspected recommendations.
Regenerate JSON from cached pages without downloading anything
    python collect_recipes.py export
To also create a spreadsheet copy, run
    python collect_recipes.py export --csv

Open cookbook_data/recipes.json to inspect the generated recipe array.
Edit cookbook_data/my_review.json for personal notes, ratings and decisions.
Keep recipe_id values unchanged. Existing CSV files are snapshots. Once
the JSON review file exists, later edits to the CSV are ignored.
The exporter uses structured recipe data without an API key.
Successful AI summaries take precedence when available.
download_status reports whether the page downloaded. extraction_status
is complete when both ingredient and instruction lists contain text.
This does not verify quantities, accuracy or that every step is present.
Check needs_review.json for missing fields, errors and ambiguous pages.
Check input_issues.json separately for rejected links from the last collection.
Keep your own notes in my_review.json. The generated index and reports
are replaced on export and include all pages cached in that output folder.

QUICK START FOR THE THREE JACBONFERT BOARDS
Open Git Bash in this directory and run
    python collect_boards.py
The collector uses its own Firefox profile in
%LOCALAPPDATA%\PinterestCookbookCollector\Firefox. Keep this folder private.
Sign in in Firefox if prompted. No terminal input is needed.
Collection starts automatically when Pinterest shows your account controls.
If already signed in but still waiting, open the Food board in that tab
    https://www.pinterest.com/jacbonfert/food/
Keep Firefox open until pin checks finish. Run one collector at a time.
The --headless test still uses a separate signed-out session. To install
Playwright on a fresh copy, run
    python -m pip install --target .browser-packages playwright
    PYTHONPATH=.browser-packages python -m playwright install firefox

The script saves confirmed_board_links.json and downloads publisher pages into
cookbook_data/pages. Check cookbook_data/recipes.json and input_issues.json.
Some pins lack publisher links. Pinterest may limit results or change its
layout. Compare counts with the boards and check for unrelated links.
Each scan rebuilds the list from board feeds. Missing feed data can cause undercounts. For a preview without publisher downloads use
    python collect_boards.py --links-only
To collect from that file later use
    python collect_recipes.py collect --links confirmed_board_links.json
The following original instructions cover the alternative API and CSV modes.
FAMILY COOKBOOK COLLECTOR
=========================

A two-stage Python workflow for the 634 pins across Food, Health Food
and Desserts. Use Windows PowerShell or Command Prompt. Python 3.10 or
newer required; no third-party Python packages needed.

STEP 1: GET THE ORIGINAL RECIPE LINKS

The collector needs original recipe website URLs, not Pinterest pin URLs.

Option A: Have Jacqueline request a copy of her own Pinterest data:
Pinterest > Settings > Privacy and data > Request your data > Start request.
See https://help.pinterest.com/en/article/download-your-pinterest-data
Pinterest's export format and whether it exposes every destination URL
are not guaranteed. Open the export and convert the links to links.csv.
If necessary, ask ChatGPT to inspect the saved-pins/boards portion of the
export and create the CSV. Do not share unrelated private account data.

Option B: With approved Pinterest developer API access, Jacqueline can
authorize an OAuth token with boards:read and pins:read. Set the token
locally (in PowerShell, $env:PINTEREST_ACCESS_TOKEN = "YOUR_TOKEN"), then:
    python collect_recipes.py pinterest --boards "Food,Health Food,Desserts,Deserts"
This calls the official board/pin endpoints and writes links.json.
It does NOT use a Pinterest password or scrape Pinterest pages.
Developer API access and permission are prerequisites; it is not a
workaround for private boards or blocked access. Change board names to
match the actual account. API and export are alternative routes.

Option C: Create links.csv yourself using these four column headers:
    board,source_url,pin_url,pin_title
Example (illustrative only; replace example.com with an actual recipe):
    Food,https://example.com/chicken,https://www.pinterest.com/pin/123/,Chicken
    Desserts,https://example.com/cake,,Cake
Only board and source_url are necessary; pin_url and pin_title are optional.
Rows with missing or Pinterest-only links are written to input_issues.json.

STEP 2: COLLECT WEBSITE DATA (NO AI/API CHARGE)

For CSV input, use --links links.csv instead of --links links.json in each command.

Extract this ZIP, open Git Bash in that folder, and run:
    python collect_recipes.py collect --links links.json --limit 5
Review cookbook_data/recipes.json and cookbook_data/input_issues.json.
If the results look good, run:
    python collect_recipes.py collect --links links.json

The collector requests only the linked public recipe page, checks robots.txt,
paces requests, follows public redirects, and extracts Recipe JSON-LD and
readable page text, not an entire site. It does not bypass login walls,
CAPTCHAs or blocks. It saves public source page data for local review.
Duplicate URLs (excluding common tracking parameters) retain all board names.
Some equivalent URLs with different paths may still be duplicates.
Review error rows manually. To retry failed downloads:
    python collect_recipes.py collect --links links.json --retry-failed

STEP 3: SUMMARIZE WITH AI (OPTIONAL, BILLED BY OPENAI API)

You do not need the API for Step 2. For this stage, obtain an OpenAI API key
from your own API account and configure billing separately from ChatGPT Plus.
In PowerShell:
    $env:OPENAI_API_KEY = "YOUR_API_KEY"
In Command Prompt:
    set OPENAI_API_KEY=YOUR_API_KEY
Never put your real key into a script, CSV, or shared cookbook file.

Start with a small batch:
    python collect_recipes.py summarize --limit 5
Then inspect the results; if happy with the quality and cost:
    python collect_recipes.py summarize

The AI pass sends structured recipe fields, or a capped article text
extract if there is no Recipe markup, plus the original publisher URL and
page title to the OpenAI API. It does not send your Pinterest login/token,
pin list, personal notes or review sheet. It asks for factual, complete
ingredients, rewritten directions, an original summary, and review notes.
No health or medical recommendations are generated. A non-recipe page
may instead be classified as non_recipe or needs_review.

The default model is gpt-6.1-terra; use --model YOUR_AVAILABLE_MODEL to
change it. Charges depend on the model, page length, and number of requests.
Check https://openai.com/api/pricing/ and your own usage before all 634.
Restarting skips successful summaries. To retry failed AI calls:
    python collect_recipes.py summarize --retry-failed
If an API key/quota/permission error occurs, the AI run stops rather
than continuing to send requests across the whole collection.

STEP 4: REVIEW AND PREPARE PICTURES

The cookbook_data folder contains:
    pages/                 Cached publisher data, one JSON file per URL.
    summaries/             AI cookbook data, one JSON file per URL.
    recipes.json           Consolidated structured recipe database.
    needs_review.json      Flagged recipes and errors.
    input_issues.json       Bad, blank or non-publisher source links.
    my_review.json          Your separate editable choices and ratings.
    cookbook_draft.txt     Text draft of successfully summarized recipes.

Open my_review.json in a text editor to select favorites, rate dishes and add notes.
Save edits before running commands. Existing review fields are preserved on later runs.

Photos: the tool records the publisher's recipe photo URLs. They are NOT
automatically licensed for a cookbook. If you own the photo or have
permission to download and include it, enter photo_permission = yes,
a photo credit and photo_rights_note documenting the permission. Confirm
photo_url points to the approved photo. Then run:
    python collect_recipes.py images
This downloads only those approved images, respects the publisher's robots
rules, stores them in cookbook_data/photos, and updates my_review.json.
You can also add your own photos and note their filenames in the
own_photo_filename column. For sharing or publishing a cookbook, confirm
image rights and use original wording, with source credits.

To regenerate the output index and text draft:
    python collect_recipes.py export

IMPORTANT LIMITATIONS
- No actual Pinterest export/token was provided, so no live account was
  accessed. You must obtain the source links first.
- Some sites block automated access or require JavaScript. Those pages
  are marked for review; the script does not bypass access restrictions.
- JSON-LD coverage varies. The excerpt fallback may miss recipe details.
- AI may make transcription or interpretation errors. Verify quantities,
  temperatures, cooking times, and all flagged review notes before using.
- A working private research archive is not clearance to reproduce
  copyrighted photographs or expressive recipe prose in a published book.
- The cookbook draft is a research draft, not a finished print layout.
  The user's selection and rating fields are in my_review.json; we can use
  these during the later book-layout stage.

References:
Pinterest board API: https://developers.pinterest.com/docs/api/v5/boards-list/
Pinterest board pins: https://developers.pinterest.com/docs/api/v5/boards-list_pins/
Recipe structured data: https://schema.org/Recipe
OpenAI Responses API: https://developers.openai.com/api/docs/guides/text


