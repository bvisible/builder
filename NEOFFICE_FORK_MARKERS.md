# Neoffice fork markers

What in this repository is **ours** and not `frappe/builder`'s, and where the reason
for each divergence is written down. Every hunk of code we changed carries a
`//// Neoffice` comment saying what upstream did, what we do instead and why:
`grep -rn "////" .` is the map. This file holds what a comment cannot reach —
files with no comment syntax (JSON, CSV, binaries), generated artifacts, and the
handful of hunks a comment cannot legally sit next to.

Checked with `fork_markers.py` from `bvisible/neoffice-ci`:

```bash
curl -fsSL https://raw.githubusercontent.com/bvisible/neoffice-ci/main/scripts/fork_markers.py -o /tmp/fm.py
python3 /tmp/fm.py check --base 518e9e7d --head origin/version-15   # → see *Hunks a comment cannot reach* below
python3 /tmp/fm.py verify --base <the commit before your edits>     # a marking pass is comments only
```

Every line of a multi-line marker carries `////`, so the whole reason survives a
`grep`. A marker written on only its first line is a bug: the map keeps the
headline and loses the argument.

## builder

### The base, and how it was established

| | |
|---|---|
| Fork | `bvisible/builder`, branch **`version-15`** |
| Upstream | `frappe/builder` (`upstream`), default branch **`develop`** |
| **BASE** | **`518e9e7d2c71c9ea4b2960daf67620b32a5cdf01`** — *fix: prevent arrow keys clobbering text InlineInput fields (#661)*, 2026-07-09, Dhruv Chauhan |
| Brought in by | `9864c9a0` *merge: upstream v1.28.2 (develop 518e9e7d) into version-15*, 2026-07-09 |

The branch name is not the base. `git merge-base --is-ancestor` over every
upstream ref shows that our `version-15` fully contains **34 upstream branch
tips** — `for-release-v1.22.0` (`994750a5`) and 33 topic branches — but the
newest upstream commit it contains is the merge-base with `develop`/`master`,
`518e9e7d` (2026-07-09). Every one of those contained tips is older, so **BASE =
the merge-base with `develop`**, which is also exactly the upstream tip our last
sync merged. `git merge-base --all origin/version-15 upstream/develop` returns a
single commit, so there is no ambiguity.

**Attribution.** `git rev-list origin/version-15 ^BASE ^upstream/develop ^upstream/master`
= **433 commits** (416 non-merge + 17 merges), authored by Jérémy Christillin
(385), `github-actions[bot]` (40, the built-asset commits), Claude (6), Jeremy (2).
`git cherry upstream/develop origin/version-15 BASE` marks all 416 non-merge
commits `+` — not one of them exists upstream in any form. There is **no
`(cherry picked from commit …)` line** anywhere in the range: this fork carries no
backport. Blamed (without `-w`) on a random sample of 60 of the 308 code hunks the
checker first reported unmarked, **148 of the 150 distinct blamed commits are
ours**; the two exceptions are upstream lines our merges kept and are both marked
in place (`builder/api.py:11`, `frontend/src/components/BuilderCanvas.vue:175`).

Upstream moved **1084 commits** on `develop` since BASE. The diff BASE→HEAD is
**299 files, +58 194 / −4 007** (260 added, 38 modified, 1 removed; `git` reports
one of them as a rename, `builder/www/__pycache__/__init__.py` →
`builder/site_ai/ingestion/__init__.py`, only because both files are empty).

### What the marking pass changed

| | hunks the checker reports unmarked |
|---|---|
| before the pass | **345** (215 added, 93 modified, 30 non-commentable, 7 removed-only) |
| after | **3**, all three unreachable by construction — see *Hunks a comment cannot reach* |

The pass is **comments only**: `fork_markers.py verify` reports no added
non-comment line at any step; where it reports a *removed* line (it refuses every
removal by design) the removal is a comment being rewritten, and the rewrite is
proven inert — `@vue/compiler-sfc` emits byte-identical code for the `.vue` files
before and after, `jinja2.Environment.compile` byte-identical Python for the
templates, `py_compile` and `node --check` pass on everything else.

**No file of ours is byte-identical to upstream's.** The three paths we and
upstream both added independently (`builder/locale/fr.po`, `builder/locale/main.pot`,
`frontend/src/translation.ts`) differ on both sides — see *Merge forecast*.

### Files with no comment syntax

The checker treats a non-commentable file as marked once this manifest names its
full path.

#### DocType JSON — modified upstream doctypes, field by field

| File | Our fields / values | Why | Should be a Custom Field? |
|---|---|---|---|
| `builder/builder/doctype/builder_page/builder_page.json` | `ai_generated_at` (Datetime, hidden, read_only, no_copy) | written by the site-generation worker when it creates the page | **yes** — pure Neoffice state on an upstream doctype |
| | `ai_blocks_hash` (Data, hidden, read_only, no_copy) | hash of the blocks at generation time, so we can tell an untouched generated page from one the client edited | **yes** |
| | both added to `field_order` after `template_group` | | |
| | `held_by_build` (Long Text, hidden, read_only, no_copy), after `ai_blocks_hash` | what publishing a page the site build held back puts in place again: its entry in the menu and the links to it (`site_ai/nora/held_pages.py`) | **yes** |
| | `page_nature` (Select: Designed / Information / Legal, default Designed), `legal_type` (Select, shown when Legal), both after `ai_blocks_hash` | the site editor writes information and legal pages without the canvas, and the footer links the legal ones | no (they are part of the page) |
| | trailing newline removed at EOF | accident, not intent — take upstream's EOF at the merge | — |
| `builder/builder/doctype/block_template/block_template.json` | `description` (Small Text) + its `field_order` entry | the AI generator picks a template by its description | **yes** |
| | `category.options` rewritten: `Shop\|Hero\|Features\|Steps\|Stats\|Testimonials\|Pricing\|Team\|FAQ\|Gallery\|Call to action\|Contact\|Navbar\|Content\|Footer\|Form\|Card\|Structure\|Basic\|Typography\|Media\|Advanced` (the ten between `Hero` and `Navbar` are the sections of the hub's library, added 2026-10-31) | upstream's options describe markup (`Basic Forms`, `Form parts`); ours describe page sections, which is what a generator has to choose by. **Upstream's `Basic Forms` and `Form parts` are dropped** — a site that used them keeps the stored value, which no longer validates | no (it is the same field, re-optioned) — but the merge must re-merge the two option lists, not pick a side |
| | `hub_block` (Data, read_only, search_index), `hub_hash` (Data, hidden, read_only) + their `field_order` entries, after `sort_order` | the id of the hub block a template is drawn from and the hash it was drawn at: `site_ai/nora/hub_templates.py` keeps the rows that carry a `hub_block` in line with the hub and never touches the others | **yes** |

`frontend/src/stores/blockTemplateStore.ts` carries the same list on the client
and must stay in step with the JSON.

#### DocType JSON — entirely ours (no upstream equivalent)

Every field in these files is ours; the `.py` beside each carries the header
marker that says what the doctype is for.

- `builder/builder/doctype/builder_chat_message/builder_chat_message.json`
- `builder/builder/doctype/builder_chat_session/builder_chat_session.json`
- `builder/builder/doctype/builder_content_asset/builder_content_asset.json`
- `builder/builder/doctype/builder_shortcode/builder_shortcode.json`
- `builder/builder/doctype/site_menu/site_menu.json` (the menus of a site, a tree)
- `builder/builder/doctype/builder_site_inspiration/builder_site_inspiration.json`
- `builder/builder/doctype/website_footer_link/website_footer_link.json`
- `builder/builder/doctype/website_header_footer_config/website_header_footer_config.json`
- `builder/builder/doctype/website_header_footer_variant/website_header_footer_variant.json`
- `builder/builder/doctype/website_menu_item/website_menu_item.json`
- `builder/builder/doctype/website_plugin/website_plugin.json`

#### Block templates — entirely ours (no upstream equivalent)

Blocks a page author drops from the editor's panel, stored as files and loaded by
`sync_block_templates()` on every migrate. Upstream ships its own block templates in
this folder; these three are ours, markup, field names and texts alike. They are not
free-form markup: each one must carry what the contact form's defence needs (the
endpoint's field names, the hidden field, a status line, and `data-label` on every
option of a question), or a visitor presses Send and nobody ever receives anything.
What they must honour is written in `builder/public/js/neo_contact_form.js`, the one
runtime that drives them, and checked by `builder/tests/test_contact_form_templates.py`.

- `builder/builder/builder_block_template/contact_form_simple/contact_form_simple.json`
- `builder/builder/builder_block_template/contact_form_steps/contact_form_steps.json`
- `builder/builder/builder_block_template/contact_form_questions/contact_form_questions.json`

#### Upstream block templates we removed — forms that post nowhere

`Form 1`, `Form 2` and `Form 3` (with their previews under `builder/www/builder_assets/`) were
markup and nothing else: their `<form>` carried no `action` and no `method`, so a visitor filled one
in, pressed the button, and the page reloaded having sent nothing. Dropped on 2026-10-17 along with
the rows on every instance (patch `drop_legacy_form_templates`), because hiding them behind a
category our panel no longer draws only hid the trap: one category fix would have put a dead contact
form one click away, and within the site generator's reach. What replaces them: the three
`contact_form_*` templates, which post to the endpoint that stores the message
(neoffice-maintenance#1593). At a merge, do not take them back.

#### Vendored data — `builder/site_ai/design_data/data/*.csv`

Copied verbatim from `nextlevelbuilder/ui-ux-pro-max-skill` (MIT, upstream
`f8ac5e1266dba8354ea96e19994d9f4345e7ec31`) on 2026-07-18 by `5502544c`. **Never
hand-edit**: refresh by re-copying from that project and re-running
`scripts/validate_data.py` — see `builder/site_ai/design_data/README.md`.

`builder/site_ai/design_data/data/app-interface.csv` ·
`builder/site_ai/design_data/data/charts.csv` ·
`builder/site_ai/design_data/data/colors.csv` ·
`builder/site_ai/design_data/data/google-fonts.csv` ·
`builder/site_ai/design_data/data/icons.csv` ·
`builder/site_ai/design_data/data/landing.csv` ·
`builder/site_ai/design_data/data/motion.csv` ·
`builder/site_ai/design_data/data/products.csv` ·
`builder/site_ai/design_data/data/react-performance.csv` ·
`builder/site_ai/design_data/data/styles.csv` ·
`builder/site_ai/design_data/data/typography.csv` ·
`builder/site_ai/design_data/data/ui-reasoning.csv` ·
`builder/site_ai/design_data/data/ux-guidelines.csv`

#### package manifests

- `package.json` — the root `build` script became a **gate**: it skips the build
  when `builder/public/frontend/assets` already exists, unless `FORCE_REBUILD=1`.
  A client server has 4 GB of RAM and `vite build` OOM-kills there; CI (16 GB)
  always rebuilds. `build:force` is the original script, kept under a new name.
- `frontend/package.json` — `build` gained `NODE_OPTIONS=--max-old-space-size=4096`
  for the same reason.
- `builder/neoffice_editor/package.json` — entirely ours (2026-12-11): the project of our editor
  extension (`builder_plugins` hook). Its only script is `vite build`, run by CI
  (`build-frontend.yml`), never chained into the root `build`, so a server never installs or builds
  it; the SDK is linked from `frontend/plugin-sdk`. Its lockfile is skipped by the checker.

#### stray files that should not be in the repository

- `errors.log` — a single line, `[Thu Feb  5 10:15:53 CET 2026] Error on osiris:
  All configured authentication methods failed`. Committed by accident. Delete it;
  it is not a divergence anyone has to carry.
- `dump.rdb` — a 105 KB Redis dump, committed by accident (binary, so the checker
  never even reports it). Delete it.

### Generated artifacts — mark the source, never the artifact

These are build outputs. Upstream ignores them; we commit them so a client
instance pulls a built SPA instead of running vite (the *commit-the-build*
pattern). **The intent lives in `.gitignore`, `frontend/vite.config.mjs`,
`package.json` and `.github/workflows/build-frontend.yml`, all of which carry
markers.** At a merge, rebuild rather than resolve.

- `builder/public/frontend/**` — 63 files (vite chunks, CSS, fonts, logos).
  Skipped by the checker.
- `builder/www/_builder.html` — the SPA shell vite writes from
  `frontend/index.html` (`frappe-ui`'s vite plugin, `indexHtmlPath` in
  `frontend/vite.config.mjs`). A marker was put in it on 2026-09-04 and the very
  next build took it back out: `4d66cb31` *[skip-build] frontend artifacts for
  705d2a7b* removed all five lines, three hours later. **This file cannot hold a
  marker** — it is regenerated from a source that has none, and marking that
  source is wrong too, because `frontend/index.html` is byte-identical to
  upstream's and would only manufacture a merge conflict. This entry is the
  durable record, and the *Artifact* table below is what the checker reads to
  skip the file (since 2026-09-13; before that it reported the file at every push).
- `frontend/components.d.ts` — written by `unplugin-vue-components`. Its
  divergence is nothing but the list of the `.vue` components we added.
  Markers were written into it once; a local `vite` run wiped every one of them,
  which is the whole reason the artifact table exists — so it is named there now
  rather than carrying comments a build deletes (2026-09-16).
  **Regenerate this file at the merge; never resolve it by hand.**

| Artifact | Why it carries no marker |
|---|---|
| `builder/public/reset.css` | written from `frontend/src/reset.css` by `yarn build:reset` (minified, and `scripts/strip-css-comments.js` strips every comment): the marker lives in the source |
| `builder/www/_builder.html` | the SPA shell vite rewrites from `frontend/index.html` at every build: a marker written in it is gone at the next one (`4d66cb31`) |
| `builder/public/builder_plugins/**` | our editor extension as CI builds it from `builder/neoffice_editor` (minified `main.js`, its chunks, the manifest and icon the SDK copies): the markers live in the sources (2026-12-11) |
| `builder/public/site_editor/site-editor.js` | the site editor as CI builds it from `frontend/src/site-editor` (one minified file): the markers live in the sources (2026-12-16) |
| `frontend/components.d.ts` | written by `unplugin-vue-components` at every build: its only divergence is the list of the `.vue` files we added, and a marker written in it is wiped by the next `vite` run (2026-09-16) |

### Binaries and translations (no comment syntax, not flagged by the checker)

- `builder/public/icon-builder-website.jpg` — the Neoffice Website icon on the
  apps screen (`hooks.py: add_to_apps_screen`, marked there).
- `builder/public/images/builder-bot.svg` — carries its own marker (SVG is markup).
- `builder/locale/fr.po`, `builder/locale/main.pot` — our French catalogue, served
  to the SPA by `builder/i18n.py`. The checker skips `/locale/`. **Upstream added
  its own `fr.po`/`main.pot` after BASE** — see *Merge forecast*.
- `yarn.lock` — +152 / −3816 against BASE. Regenerate at the merge, do not resolve.
- `.github/workflows/{build-frontend,fork-markers,tests,upstream-preview}.yml` —
  all four are ours (upstream has none of them). The checker skips `.github/`.

### Hunks a comment cannot reach

Of the hunks `fork_markers.py check` reports, **two** will always be there.
Neither is unmarked by neglect; each is somewhere a marker cannot legally sit.
The reason for each lives here.

| File | What changed | Why no marker | Where the reason is |
|---|---|---|---|
| `frontend/src/components/DashboardHead.vue` | `:placeholder="__('Filter by title or route')"`, i18n pass `bd5dc7f1` | the line is **inside a multi-line opening tag** (`<BuilderInput …>`), between two attributes: neither `<!-- -->` nor `//` is legal there | on `<BuilderInput` and at the top of the `<template>` — but the checker only looks 3 lines up, and `class` + `type` sit in between |
| `frontend/src/components/Settings/GlobalAI.vue` | `:placeholder="preset === 'ollama' ? … "`, provider-aware, `c58af069` | same: inside `<FormControl …>` | on `<FormControl`, four lines above |

The two Vue hunks are one line each and change nothing but a translated string.
Raising `LOOKBACK` in the checker would silence them, a change to
`bvisible/neoffice-ci`, not to this fork. `builder/www/_builder.html`, the third
row of this table until 2026-09-13, is now skipped through the *Artifact* table
(see *Generated artifacts*).

### Files we added and deliberately left unmarked

Every commentable file we added carries a
`//// Neoffice — added file (no upstream equivalent): …` header — **212 of them** (2026-09-13).
Fourteen do not, on purpose:

| File | Content |
|---|---|
| `builder/site_ai/ingestion/__init__.py` | empty |
| `builder/builder/doctype/builder_chat_message/__init__.py` | empty |
| `builder/builder/doctype/builder_chat_session/__init__.py` | empty |
| `builder/builder/doctype/builder_content_asset/__init__.py` | empty |
| `builder/builder/doctype/website_header_footer_variant/__init__.py` | empty |
| `builder/builder/doctype/website_plugin/__init__.py` | empty |
| `builder/overrides/__init__.py` | empty |
| `builder/builder/doctype/builder_shortcode/__init__.py` | the two-line copyright header `bench new-doctype` writes |
| `builder/builder/doctype/builder_site_inspiration/__init__.py` | idem |
| `builder/builder/doctype/website_footer_link/__init__.py` | idem |
| `builder/builder/doctype/website_header_footer_config/__init__.py` | idem |
| `builder/builder/doctype/website_menu_item/__init__.py` | idem |
| `builder/hf_utils/__init__.py` | idem |
| `builder/tests/__init__.py` | one line, `# Builder Tests Module` |

**Why.** These carry no intent to record. A package marker file exists because
Python needs it and `bench new-doctype` writes it; its content is either nothing
at all or a boilerplate line generated verbatim, identical to the one in every
upstream doctype folder. A `//// Neoffice` header on an empty file says only
"this directory is ours", which the marked `.py` next to it already says with the
reason. The checker never flags them either — a file whose every line is a
comment, or which has no line at all, produces no code hunk. **The one that does
carry intent, `builder/site_ai/__init__.py`, is marked**: it is not empty, it explains
the lazy `__getattr__` that replaced eager imports.

### Whitespace-only divergence

- `builder/builder/doctype/builder_page/builder_page.json` — the file lost its
  trailing newline. **Take upstream's at the merge.**

### Two upstream files we still carry after upstream removed them

- `builder/www/_builder.html` — upstream gitignored it in `5d9cb881` (2024); we
  re-added it in `7fac350e` when the commit-the-build pattern landed.
- `builder/tests/__init__.py` — upstream removed the placeholder tests folder in
  `556a88ec`; we re-added it in `9e4a19d5` for the AI tests. Its only line is a
  comment, so the checker never flags it.
- `builder/www/__pycache__/__init__.py` — an accidentally committed `__pycache__`
  file that upstream still carries at BASE; we deleted it. Take our side.

### Merge of upstream v1.38.0 (2026-11-13)

Upstream moved 249 commits from v1.36.6; 24 files conflicted. What the merge decided, beyond the hunks it marked:

- **Two "plugins", two things.** Upstream 1.38 has *editor plugins*: code a Builder Hub serves, installed as
  `Builder Plugin` rows, run in the editor (package `builder/plugins/`, the editor's Plugins tab, the Settings pane
  `global_plugins` / `Settings/GlobalPlugins.vue`; Bob's `write_plugin` is off on a managed instance, see
  `MANAGED_DISABLED_TOOLS` in `builder/site_ai/capabilities.py`). Ours is the *plugin registry*: a capability of the site turned on
  or off (`Website Plugin`, 45e67b23). Our registry lived in the module `builder/plugins.py`, which upstream's package
  shadows: it moved into `builder/plugins/__init__.py` (upstream's is empty), so `builder.plugins.route_guard`
  (`before_request`), `get_capabilities` and `list_plugins` keep their paths. Our Settings pane became
  `global_site_plugins`, "Site plugins", `Settings/GlobalSitePlugins.vue`; upstream's keeps its name, file and label.
- **Bob writes page markup now, our site generator still writes YAML.** Upstream replaced the YAML its agent read and
  wrote with a line format (`builder/ai/markup.py`, `expand_page_markup`, `edit_page`). Our pipeline
  (`builder/site_ai/nora`) and its section recipes produce YAML: `parse_generation_yaml`, `unwrap_root` and
  `expand_page_yaml` are kept in `builder/ai/page_writer.py`, as upstream had them in 1.36.6, and both paths land in
  `convert_node`. `frontend/src/components/ai/yaml.ts` is deleted with upstream's YAML parser; its two changes of ours
  that still matter (`STYLE_BINDINGS`) moved to `ai/blockFields.ts`, where upstream moved `bindingEntry`.
- **LiteLLM stays at 1.100.4** (CVE-2026-114612); upstream's range would let an install resolve below the fix.
- **The host-only guard** (`builder.site_ai.capabilities.host_ai_settings_only`) follows upstream's renames:
  `connect_ai_provider` replaces `verify_ai_key` and `setup_ai_provider`, and the browser-link sign-in and the
  hand-picked models (`get_addable_models`, `add_ai_model`) are the host's too. `builder/tests/test_host_owns_ai_settings.py`
  lists them and fails on a new endpoint of the family.
- **Frappe Cloud v2 panels** (billing, trial card, domains, website clone) need Cloud Settings, which Frappe v15 does
  not have: the editor's boot says `cloud_settings = {enabled: false}` and every one of them stays hidden, with no
  request. Nothing to mask. The server refuses too: `builder/clone_onboarding.py` (the website clone) answers only
  where Cloud Settings is on, and it would make a System Manager service user with API keys (`clone-service@example.com`),
  which our rule forbids (System Manager is Administrator alone). Decide both at the move to Frappe v16.
- `yarn.lock` regenerated from upstream's, without the `frappe-ui` workspace (the submodule a CI checkout does not
  fetch), as before.

| Contract | Rule | Pattern | Why |
| --- | --- | --- | --- |
| `pyproject.toml` | absent | `"litellm>=` | CVE-2026-114612: LiteLLM stays pinned to 1.100.4, the first version past the fix; upstream 1.38.0 allows >=1.95.1 again. |
| `pyproject.toml` | present | `"litellm==1\.1\d\d\.` | same: an exact version, 1.100 or later (move the pin up on purpose, never back to a range). |
| `builder/plugins/__init__.py` | present | `^def route_guard\(` | the plugin registry lives in the package since 1.38.0 (a package shadows a module of its name): before_request calls builder.plugins.route_guard on every request. |
| `builder/ai/skills/forms-and-data.md` | absent | `\(contact,` | a contact form is the site's contact_form include, never connect_form: upstream's skill lists contact among the forms to connect. |
| `builder/ai/prompts.py` | present | `a CONTACT form` | the same rule in the agent's instructions (a second contact form opened a DocType nobody read, 2026-10-19). |
| `builder/www/404.py` | absent | `^no_cache = 1` | neoffice-maintenance#2727: a module-level no_cache kept every not-found page out of frappe's page cache, so each robot probe rendered the site chrome again (~200 ms of a worker); upstream's 404.py has one. |
| `builder/www/404.py` | present | `context\.no_cache = 1 if _kept_out_of_the_cache\(installed\) else 0` | same: the page goes into the cache, keyed by language and website profile (our frappe fork's cache_html), unless it depends on the address. |
| `builder/www/404.py` | present | `if frappe\.session\.user != "Guest":` | same: a signed-in person's rendering is never written to the page cache, which is the anonymous visitor's. |
| `builder/ai/agent/loop.py` | present | `get_assistant_name` | the assistant's name comes from the instance (`{ASSISTANT_NAME}` in the prompts), never a hard-coded "Bob" (merge of develop 044511ca, 2026-12-18). |
| `builder/ai/agent/loop.py` | present | `def send_back_claim\(` | a reply that says a build is done, announces a question, writes a tool call or a card as text, with no tool run, goes back to the model once (builder/site_ai/nora/claims.py). |
| `builder/ai/agent/loop.py` | present | `agent_job_timeout` | a Nora turn that generates a site runs 90 minutes and more inside one turn: the clock is the job's, not upstream's fixed turn budget. |
| `builder/ai/api.py` | present | `not_site_homes\(\)` | the editor's chat list leaves out the Website tab's conversations (home `site:<profile>`). |
| `builder/site_ai/nora/site_chat.py` | present | `^def site_home\(` | the Website tab's conversations live at the home `site:<profile>`, on their own workspace (SiteWorkspace), as pages of the site. |
| `builder/ai/agent/page/workspace.py` | present | `PAGE_CHANGED_ELSEWHERE` | a draft changed by someone else while a turn works is never overwritten (draft version check), and the turn is told. |

### Merge of upstream v1.40.1 (2026-12-11)

Upstream moved 148 commits from v1.38.0 (the tag: `develop` is about 260 commits further, with the agent rework of
`a7e349f09`, and v1.40.1 is not one of its ancestors); 17 files conflicted. What the merge decided, beyond the hunks
it marked:

- **Bob edits, creates and publishes other pages now** (`builder/ai/agent/page_changes.py`, `edit_page` with a
  `page`, `create_page`, `publish_pages`). On an instance of several sites each stays in the site the agent works
  for (`builder/ai/agent/tools/site_scope.py`, neoffice-maintenance#474): a route or a title names this site's page,
  another site's page is refused for an edit and for a publish, and a new page is tagged with the site's Website
  Profile, its route checked among the site's own and the shared pages. `builder/tests/test_agent_site_scope.py`
  proves each.
- **Several images and a video per message** (`builder/ai/attachments.py`, `TurnImages`) replace `image_url`,
  `image_file_url` and `save_attached_image`. The Website workspace's Nora tab (`builder/site_ai/nora/site_chat.py`)
  sends through `TurnImages`; `run_site_job` still converts a job queued before the update.
- **The editor lists its own AI sessions only** (since the merge of upstream `develop` 044511ca, 2026-12-18, a session
  has a `home`): `list_ai_sessions` leaves out the Website tab's sessions (home `site:<profile>`,
  `site_chat.not_site_homes()`), where upstream lists every session of the user. `list_page_ai_sessions` and
  `editor_sessions_on_page` no longer exist.
- **`continue_session`** (upstream's resume after a card) runs on our queue (`agent_queue`, `turn_job_id`) and hands
  a Website-tab job back to `resume_job`.
- **Block templates**: upstream's `BuilderBlockTemplates.vue`, with our wide cards moved to `BlockTemplateCard.vue`
  and our document categories to `BlockTemplates.ts`.
- **Dashboard views of plugins** show in upstream's `DashboardSidebar` only: our NeoCockpit sidebar does not list
  them yet.
- **Bob's page card and the builds of new pages** (1.39, 1.40) are drawn in the Chat tab by Nora's conversation
  (`frontend/src/components/ai/noraEditorChat.ts`: one card per page, « Leave out » / « Include », then how each page
  came out), not by upstream's `AIPageCard` and `AIPageBuild`, which stay the fallback panel's. « Go back » keeps
  upstream's `canRevert` there. The card's sentences in `pageChanges.ts` go through `__()`, whole ones.
- **Taken from `develop` as separate commits, since the tag lacks them**: the prosemirror pins of `c2359fc52` (paste
  XSS, GHSA-c8x8-7fp4-3x9w: `package.json` resolutions and `yarn.lock` as upstream's backport to `master`) and the
  route cache of `917081447` (`builder_page.py`, marked). `c8d5476be` needed nothing: our `make_click_log` already
  had its rate limit.
- `yarn.lock` regenerated from upstream's, without the `frappe-ui` workspace, as before.

### Merge of upstream `develop` 044511ca (2026-12-18)

Upstream moved 233 commits from the merge base 22.11, among them the generic agent (PR 1199: one workspace per
turn, `ToolContext` for the tools, the hook `builder_agent_workspace`) and its two-level `AgentWorkspace` (`fe1c84b9c`).
32 files conflicted. What the merge decided, beyond the hunks it marked:

- **Our runner deltas moved into upstream's `AgentRunner`** (`builder/ai/agent/loop.py`): the assistant's name, the turn
  clock of the job (`llm.agent_job_timeout`), the session heartbeat (`locks`), the repeated-call warning, the send-backs
  of a claimed build, a question or a card written as text (`send_back_claim`), the text card (`cards.materialise_text_card`),
  argument coercion, the quota/balance refusal, the translated hints. A job queued by the previous build still runs
  (`run_agent_job`, `run_site_job` accept `page_id`, `context`, `image_url`): the queue need not be purged for Nora.
- **The Website tab is a workspace**: `SiteWorkspace(PageWorkspace)` at the home `site:<profile>`, one runner
  (`SiteChatRunner`) thin over upstream's, events on the session channel (`event_channel`). Its conversations are told
  apart by their home, not by a page; `builder/builder/patches/move_site_chats_to_site_homes.py` moves the existing
  ones. `Builder AI Session Page` and the `page` field are gone (upstream's `move_ai_sessions_to_homes`).
- **Our approval tools are upstream's `needs_approval`** (`create_site_form`, `update_site_form`, `delete_site`): the
  card's kind is the tool's name, the handlers are `pending.apply_*`.
- **Tools our apps bring** still come through `builder_agent_tools` (deprecated upstream, read by `registry.hook_tools`,
  tolerant of an app that fails); a tool carries its own `label`. `builder_agent_context` is read the same way.
- **Frappe 15**: `clone_onboarding.py` passed `rate_limit=` to `frappe.whitelist` (a v16 argument): dropped; the tests
  use `IntegrationTestCase` (our frappe fork's alias).
- **Built assets**: `builder/public/frontend/**` is rebuilt by `build-frontend.yml`, never by hand.

### Merge forecast

**36 files are modified on both sides** since BASE (built assets excluded — none
of those is touched by upstream):

`.gitignore` · `builder/api.py` · `builder/builder/doctype/builder_page/builder_page.{json,py}` ·
`builder/builder/doctype/builder_page/test_builder_page.py` · `builder/hooks.py` ·
`builder/install.py` · `builder/locale/{fr.po,main.pot}` · `builder/patches.txt` ·
`builder/templates/generators/webpage.html` · `frontend/components.d.ts` ·
`frontend/package.json` · `frontend/vite.config.mjs` · `package.json` · `pyproject.toml` ·
`yarn.lock` · and 15 files under `frontend/src/` (`main.ts`, `translation.ts`,
`components/BuilderCanvas.vue`, `BuilderSettings.vue`, `BuilderToolbar.vue`,
`BuilderCommandPalette.vue`, `BuilderBlockTemplates.vue`, `DashboardContent.vue`,
`DashboardHead.vue`, `DashboardSidebar.vue`, `DashboardToolbar.vue`, `PageCard.vue`,
`PageListItem.vue`, `Modals/NewBlockTemplate.vue`, `Settings/GlobalAI.vue`,
`BlockPropertySections/LayoutSection.ts`, `composables/useDashboardState.ts`,
`pages/PageBuilderDashboard.vue`, `stores/blockTemplateStore.ts`).

The four things that will hurt:

1. **Upstream now has its own `builder/site_ai/`.** 55 files (`agent/`, `api.py`,
   `llm.py`, `codex.py`, `page_writer.py`, `prompts.py`, `session.py`, 20 `test_*.py`…),
   with **no `builder/site_ai/__init__.py`** — an implicit namespace package. No path
   collides with our 68 files **except one that git will not report**: upstream's
   module `builder/site_ai/prompts.py` against our package `builder/site_ai/prompts/`.
   Python resolves the package first, so after a naive merge upstream's
   `builder.site_ai.prompts` is shadowed and their imports break. Our
   `builder/site_ai/__init__.py` also turns their namespace package into a regular one.
   Decide the layout before merging, not during.
2. **Upstream implemented i18n independently** (Aug 2026): `frontend/src/translation.ts`
   (`window.translated_messages`, `frappe.translate.get_boot_translations`),
   `builder/locale/main.pot` + `fr.po`, Crowdin config. Ours predates it
   (`window.translatedMessages`, `builder.i18n.get_translations`, `builder/i18n.py`,
   `main.ts`). Three **add/add conflicts**, and our whole i18n layer is now
   redundant. Take upstream's mechanism, port our catalogue into their `fr.po`,
   and delete `builder/i18n.py` + our `translation.ts` once the strings match.
3. **`Builder Variable` was renamed `Builder Token` upstream** (`builder_variable.js/json`
   → `builder_token.js/json`, `VariableManager.vue` → `TokenManager.vue`), and
   `DimenstionSection.ts` → `DimensionSection.ts`. We do not modify any of them,
   so this should merge clean — but grep our AI prompts and generated blocks for
   the word "variable" before assuming it.
4. **`builder/templates/generators/webpage.html` and `builder/builder/doctype/builder_page/builder_page.py`.**
   Ours rewrote the document: our `webpage.html` owns `<body>` and wraps the page
   in the site chrome, and `builder_page.py` rewrites the page's own `<body>` into
   `div.builder-page-content` to match. Upstream keeps `{ { __content } }` as the
   whole document. This is the deepest structural divergence in the fork; both
   files must be resolved together, and `TestBuilderPageSiteChrome` in
   `test_builder_page.py` is the guard that says the chrome still renders.

Also worth knowing: `builder/patches.txt` — our 12 patches are appended after
upstream's list and two are inserted at the top of `[post_model_sync]`. A merge
must keep **both** sides; an entry whose module is missing kills `bench migrate`
on the whole fleet.

### English msgids instead of French source strings (2026-10-04)

House rule: the source text of a translatable string is English; the French lives in the
catalogue and the French screen is unchanged. JSON and `.po` files cannot carry a comment, so
those edits are recorded here (the code edits are marked in place with `//// Neoffice`).

- `builder/locale/fr.po` — 11 entries (the contact page block) renamed to their English msgid, or dropped when that msgid already existed with the same French. The template is marked in place.

### French catalogue entries that carry their own marker (2026-10-05)

A `.po` file can carry a translator comment, so the entries added or changed to finish the French editor
are marked in place: `grep -n '//// Neoffice' builder/locale/fr.po` lists them, each with its reason.
Sixty-six entries, three kinds: strings wrapped in `__()` that the catalogue never had (or only as an
obsolete `#~` entry), translations that were wrong (`Left`, `Right`, `{0} record`, the two role names),
and the Site blocks panel's catalogue (`hooks.py` + the bridge of `site_ai/components.py`), which
`builder.api.get_site_components` now passes through `_()`. At the upstream merge, keep ours for each of them.

## Auto-marked (fork-markers workflow)

- `scripts/import-react-sections/package.json` — renamed from `scripts/import-launch-ui/package.json` (the renderer now also takes Tailblocks components, not just launch-ui's), package name updated to `import-react-sections`, `prop-types` dependency added; the file's own `"//"` pseudo-comment marker was updated in place to match, the dependency list needs no further note (4cad3fb7 "feat(import): Tailblocks' sections are imported, and the renderer of React sections is not launch-ui's alone")

