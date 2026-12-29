# Export Lists

Export Lists writes the browser, layer and scene lists of the current
IngeTrazo file as a table. It only reads: nothing in the model is
changed.

<img width="2048" height="1152" alt="export" src="https://github.com/user-attachments/assets/b4293dbe-2051-4a9a-8ed5-a9ab7c13c827" />

Tested in IngeTrazo 0.6.6.

## Install

Install the single Python file in one IngeTrazo plugins folder, for
example the per-user folder.

## Use

Three checkboxes choose the lists, all on when the panel opens:

- **Browser (groups and components)** -- the groups and components of
  the outliner, nested groups listed under their parent, loose
  geometry as its own row.
- **Layers** -- every layer in the file.
- **Scenes** -- the saved views the file carries (`scene.saved_views`),
  plus any sheets.

**Format** chooses the output: **Text**, **CSV**, **Markdown**
(the opening format) or **JSON**.

The **Preview** is read-only and updates when a checkbox or the format
changes; the status line counts the rows of each list. Below the
preview there are three actions:

- **Refresh preview** -- read the lists again.
- **Export...** -- write the preview to a file, with the extension of
  the chosen format.
- **Copy to clipboard** -- copy the same text the preview shows.

There are no settings to save: the panel always opens with the three
lists checked and Markdown selected.

## Tables

Every table opens with `type` before `name`:

- Browser: `type, name, parent, visible, locked, material, layer,
  faces, edges`
- Layers: `type, name, parent, visible, locked, color, groups, faces`
- Scenes: `type, name, camera, section_plane, layers`

Material, layer, colour, camera, section and visible-layer values are
read when the host exposes them; a field the host does not expose is
left empty, never invented. In CSV the header opens with a `section`
column (`section,type,name,...`); in JSON each object opens with
`"type"` and then `"name"`. Markdown and Text carry one table per
list, with the row count in the title.

## License

GPL-3.0-or-later. See the header of `export_lists.py` for the full
license notice.
