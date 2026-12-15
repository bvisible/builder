<!-- //// Neoffice — added file (no upstream equivalent) -->
# neoffice_editor

The editor extension of Neoffice (manifest name `neoffice/editor`), shipped by this app through the
`builder_plugins` hook of `builder/hooks.py`.

- **Build**: CI only (`.github/workflows/build-frontend.yml`), into `builder/public/builder_plugins/neoffice_editor`,
  committed with the editor's own build. A server never runs it: the root `build` script does not chain it.
  By hand on a workstation: `yarn --cwd builder/neoffice_editor install --frozen-lockfile && yarn --cwd builder/neoffice_editor build`.
- **On**: the patch `turn_on_the_neoffice_editor_extension` enables the row at migrate; `builder.site_ai.editor_extension.keep_on`
  refuses to turn it off.
- **The move**: this extension registers our items at every site (no site key since 15.12.2026); where it does not run, the editor
  registers them itself (frontend/src/utils/neofficeExtensionGuard.ts).
  Plan and state: Obsidian `Neoffice/Builder/Projet-Builder-v15/64-Plan-Nos-Ajouts-De-L-Editeur-En-Extension-Builder-2026-12-11`.
