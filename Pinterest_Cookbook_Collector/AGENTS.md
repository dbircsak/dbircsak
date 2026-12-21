# Cookbook generation

The user rebuilds the cookbook manually. Do not run cookbook generation or
regeneration commands, including `create_cookbook_pdf.py` or `render_recipes.py`,
and do not overwrite generated cookbook files. This applies even after editing
recipes or code. Tell the user when their manual rebuild is needed. Small,
isolated tests using temporary fixtures are allowed if they do not generate or
overwrite the user's cookbook outputs.

# Recipe audit tracking

Use `cookbook_data/recipe_audit_tracker.json` as the master audit ledger and
keep the linked batch reports as evidence. After reviewing a recipe, record its
report, findings, status and current recipe-input and source-page fingerprints
using `recipe_audit_tracker.fingerprints`. After fixing a finding, record what
changed and mark it fixed only after checking the change. Update the recipe's
baseline only after reviewing the changed content; retain prior evidence and
identify the scope and date of any new baseline. Never silently mark uncertain
issues fixed. Run `python recipe_audit_tracker.py status` to identify changed
inputs, source pages, renderer changes and missing or new recipes. The initial
fingerprints were captured after the historical audits, not at review time.

For the active 100-recipe audit batch, consult its latest
`cookbook_data/recipe_audit_batch_*_manifest.json`. Save review findings and
update the tracker and manifest at checkpoints, then continue with pending
recipes within the same run. A batch is complete only when each recipe is
reviewed or individually blocked with a reason; never mark a recipe reviewed
based only on automated screening. On interruption, resume pending IDs and
report the actual count.
