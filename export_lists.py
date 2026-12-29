"""Export Lists -- export browser, layer and scene lists from IngeTrazo.

Install this single Python file in the per-user IngeTrazo plugins folder:

    %APPDATA%\\ingetrazo\\plugins\\export_lists.py

Then restart IngeTrazo and choose Extensions > Export Lists...

The panel exports three lists of the current file, each one optional:

- Browser: the groups and components of the outliner, with type,
  parent, visibility, lock, material, layer and face/edge counts
  when the host exposes them. Nested groups are listed under their
  parent, and loose geometry appears as its own row.
- Layers: every layer, with visibility, lock, colour, folder and
  how many groups and faces sit on it.
- Scenes: the saved views the file carries (scene.saved_views),
  with camera, section and visible-layer information when the host
  exposes it, plus any sheets.

The list can be written as plain text, CSV, Markdown or JSON, saved
to a file or copied to the clipboard, with a preview and row counts
in the panel before anything is written. Nothing in the model is
changed: this plugin only reads.

Copyright (C) 2026 Arthur and contributors.

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or (at
your option) any later version.

This program is distributed in the hope that it will be useful, but
WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.

SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

import csv
import io
import json

PLUGIN_NAME = "Export Lists"
PLUGIN_ID = "export_lists"

FORMATS = ("Text", "CSV", "Markdown", "JSON")
FORMAT_EXTENSIONS = {
    "Text": ".txt",
    "CSV": ".csv",
    "Markdown": ".md",
    "JSON": ".json",
}

SECTIONS = ("browser", "layers", "scenes")
SECTION_TITLES = {
    "browser": "Browser",
    "layers": "Layers",
    "scenes": "Scenes",
}
SECTION_FIELDS = {
    "browser": ("type", "name", "parent", "visible", "locked",
                "material", "layer", "faces", "edges"),
    "layers": ("type", "name", "parent", "visible", "locked",
               "color", "groups", "faces"),
    "scenes": ("type", "name", "camera", "section_plane", "layers"),
}

DEFAULT_CHOICES = {
    "browser": True,
    "layers": True,
    "scenes": True,
    "format": "Markdown",
}


def _clean_choices(raw):
    choices = dict(DEFAULT_CHOICES)
    if isinstance(raw, dict):
        for key in ("browser", "layers", "scenes"):
            if isinstance(raw.get(key), bool):
                choices[key] = raw[key]
        if raw.get("format") in FORMATS:
            choices["format"] = raw["format"]
    return choices


def _resolved(value):
    if callable(value):
        try:
            return value()
        except Exception:
            return None
    return value


def _attr(obj, *names):
    for name in names:
        try:
            value = getattr(obj, name, None)
        except Exception:
            value = None
        value = _resolved(value)
        if value is not None:
            return value
    return None


def _as_list(value):
    value = _resolved(value)
    if value is None:
        return []
    if isinstance(value, dict):
        return list(value.values())
    try:
        return list(value)
    except Exception:
        return []


def _text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple)):
        return ", ".join(_text(item) for item in value)
    name = _attr(value, "name", "title", "label")
    if isinstance(name, str) and name:
        return name
    return str(value)


def _flag(obj, *names):
    value = _attr(obj, *names)
    if isinstance(value, bool):
        return "yes" if value else "no"
    return ""


def _count(value):
    items = _as_list(value)
    return len(items) if items else 0


def _color_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    red = _attr(value, "red", "r")
    green = _attr(value, "green", "g")
    blue = _attr(value, "blue", "b")
    if red is not None and green is not None and blue is not None:
        try:
            return "#%02x%02x%02x" % (int(red), int(green), int(blue))
        except Exception:
            pass
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            parts = [float(part) for part in value[:3]]
            if max(parts) <= 1.0:
                parts = [part * 255.0 for part in parts]
            return "#%02x%02x%02x" % tuple(int(round(p)) for p in parts)
        except Exception:
            pass
    return _text(value)


def _mesh_of(obj):
    return _attr(obj, "mesh")


def _material_of(obj, mesh):
    material = _attr(obj, "material", "material_name")
    if material is not None:
        return _text(material)
    faces = _as_list(_attr(mesh, "faces")) if mesh is not None else []
    names = []
    for face in faces:
        attrs = _attr(face, "attrs")
        value = None
        if isinstance(attrs, dict):
            value = attrs.get("material") or attrs.get("material_name")
        if value is None:
            value = _attr(face, "material", "material_name")
        text = _text(value)
        if text and text not in names:
            names.append(text)
    return ", ".join(names)


def _layer_of(obj, mesh):
    layer = _attr(obj, "layer", "layer_name")
    if layer is not None:
        return _text(layer)
    edges = _as_list(_attr(mesh, "edges")) if mesh is not None else []
    names = []
    for edge in edges:
        text = _text(_attr(edge, "layer", "layer_name"))
        if text and text not in names:
            names.append(text)
    return ", ".join(names)


def _group_type(group):
    kind = _text(_attr(group, "kind", "type", "entity_type"))
    if kind:
        return kind
    if _attr(group, "definition", "component", "is_component",
             "component_name") is not None:
        return "Component"
    return "Group"


def _browser_rows(scene):
    rows = []
    seen = set()

    def visit(group, parent_name, depth):
        if id(group) in seen:
            return
        seen.add(id(group))
        mesh = _mesh_of(group)
        name = _text(_attr(group, "name", "title")) or "(unnamed)"
        rows.append({
            "name": ("  " * depth) + name,
            "type": _group_type(group),
            "parent": parent_name,
            "visible": _flag(group, "visible", "is_visible", "shown"),
            "locked": _flag(group, "locked", "is_locked"),
            "material": _material_of(group, mesh),
            "layer": _layer_of(group, mesh),
            "faces": _count(_attr(mesh, "faces")) if mesh else 0,
            "edges": _count(_attr(mesh, "edges")) if mesh else 0,
        })
        children = []
        for attr in ("groups", "children", "subgroups", "items"):
            children = _as_list(_attr(group, attr))
            if children:
                break
        for child in children:
            if _mesh_of(child) is not None or _attr(child, "name"):
                visit(child, name, depth + 1)

    for group in _as_list(_attr(scene, "groups")):
        visit(group, "", 0)

    for component in _as_list(_attr(scene, "kept_components",
                                    "components", "definitions")):
        if id(component) in seen:
            continue
        seen.add(id(component))
        mesh = _mesh_of(component)
        rows.append({
            "name": _text(_attr(component, "name", "title"))
                    or "(unnamed)",
            "type": "Component definition",
            "parent": "",
            "visible": _flag(component, "visible", "is_visible"),
            "locked": _flag(component, "locked", "is_locked"),
            "material": _material_of(component, mesh),
            "layer": _layer_of(component, mesh),
            "faces": _count(_attr(mesh, "faces")) if mesh else 0,
            "edges": _count(_attr(mesh, "edges")) if mesh else 0,
        })

    loose = _attr(scene, "loose_mesh", "mesh")
    if loose is not None:
        faces = _count(_attr(loose, "faces"))
        edges = _count(_attr(loose, "edges"))
        if faces or edges:
            rows.append({
                "name": "Loose geometry",
                "type": "Loose",
                "parent": "",
                "visible": "",
                "locked": "",
                "material": _material_of(loose, loose),
                "layer": _layer_of(loose, loose),
                "faces": faces,
                "edges": edges,
            })
    return rows


def _layer_rows(scene):
    groups = _as_list(_attr(scene, "groups"))
    loose = _attr(scene, "loose_mesh", "mesh")
    folder_parents = _attr(scene, "folder_parents")
    if not isinstance(folder_parents, dict):
        folder_parents = {}
    layer_folders = _attr(scene, "layer_folders")
    if not isinstance(layer_folders, dict):
        layer_folders = {}

    def folder_of(layer, name):
        folder = _attr(layer, "folder", "parent", "parent_name",
                       "folder_name")
        if folder is not None:
            return _text(folder)
        for carrier in (layer_folders, folder_parents):
            for key in (name, id(layer)):
                if key in carrier:
                    return _text(carrier[key])
        return ""

    rows = []
    for layer in _as_list(_attr(scene, "layers")):
        name = _text(_attr(layer, "name", "title")) or "(unnamed)"
        group_count = 0
        face_count = 0
        for group in groups:
            mesh = _mesh_of(group)
            if _layer_of(group, mesh) == name:
                group_count += 1
                face_count += _count(_attr(mesh, "faces")) if mesh else 0
        if loose is not None:
            for face in _as_list(_attr(loose, "faces")):
                if _text(_attr(face, "layer", "layer_name")) == name:
                    face_count += 1
        rows.append({
            "name": name,
            "type": "Layer",
            "parent": folder_of(layer, name),
            "visible": _flag(layer, "visible", "is_visible", "shown",
                             "on"),
            "locked": _flag(layer, "locked", "is_locked"),
            "color": _color_text(_attr(layer, "color", "colour")),
            "groups": group_count,
            "faces": face_count,
        })
    return rows


def _number_text(value):
    try:
        return "%g" % float(value)
    except Exception:
        return ""


def _point_text(value):
    value = _resolved(value)
    if value is None:
        return ""
    parts = []
    for name in ("x", "y", "z"):
        part = _attr(value, name)
        text = _number_text(part)
        if text:
            parts.append(text)
    if len(parts) == 3:
        return "(" + ", ".join(parts) + ")"
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        parts = [_number_text(part) for part in value[:3]]
        if all(parts):
            return "(" + ", ".join(parts) + ")"
    return ""


def _named_items(value):
    """Names from a list, set or mapping of layers/entities."""
    value = _resolved(value)
    if value is None:
        return ""
    if isinstance(value, dict):
        names = []
        for key, item in value.items():
            # Visibility mappings are commonly {layer_name: True}.
            if isinstance(item, bool):
                if item:
                    names.append(_text(key))
            elif item:
                names.append(_text(key))
        return ", ".join(name for name in names if name)
    if isinstance(value, (list, tuple, set)):
        names = []
        for item in value:
            if isinstance(item, bool):
                continue
            text = _text(item)
            # Never export a raw object repr/address as a layer name.
            if text and " object at 0x" not in text and text not in names:
                names.append(text)
        return ", ".join(names)
    text = _text(value)
    return "" if " object at 0x" in text else text


def _camera_text(view):
    camera = _attr(view, "camera", "camera_state", "view_camera")
    if camera is not None:
        name = _text(_attr(camera, "name", "title", "label"))
        if name and " object at 0x" not in name:
            return name
        parts = []
        for label, names in (
                ("eye", ("eye", "position", "location", "origin")),
                ("target", ("target", "look_at", "center", "centre")),
                ("up", ("up", "up_vector"))):
            point = _point_text(_attr(camera, *names))
            if point:
                parts.append(label + " " + point)
        for label, names in (
                ("fov", ("fov", "field_of_view")),
                ("projection", ("projection", "projection_type"))):
            value = _attr(camera, *names)
            text = _number_text(value) or _text(value)
            if text and " object at 0x" not in text:
                parts.append(label + " " + text)
        if parts:
            return "; ".join(parts)
    parts = []
    for label, names in (
            ("eye", ("camera_eye", "eye", "camera_position")),
            ("target", ("camera_target", "target", "look_at")),
            ("up", ("camera_up", "up"))):
        point = _point_text(_attr(view, *names))
        if point:
            parts.append(label + " " + point)
    name = _text(_attr(view, "camera_name"))
    if name:
        parts.insert(0, name)
    return "; ".join(parts)


def _section_text(view):
    section = _attr(view, "section", "active_section", "section_plane",
                    "cut_plane", "clipping_plane")
    if section is None:
        # A boolean alone still tells the reader a section was saved.
        flag = _flag(view, "section_enabled", "has_section",
                     "section_on", "cut_enabled")
        return flag
    if isinstance(section, bool):
        return "yes" if section else "no"
    name = _text(_attr(section, "name", "title", "label"))
    if name and " object at 0x" not in name:
        return name
    parts = []
    for label, names in (
            ("origin", ("origin", "position", "point", "center")),
            ("normal", ("normal", "direction", "axis"))):
        point = _point_text(_attr(section, *names))
        if point:
            parts.append(label + " " + point)
    for label, names in (
            ("offset", ("offset", "distance", "depth")),
            ("enabled", ("enabled", "active", "on"))):
        value = _attr(section, *names)
        if isinstance(value, bool):
            parts.append(label + " " + ("yes" if value else "no"))
        else:
            text = _number_text(value)
            if text:
                parts.append(label + " " + text)
    return "; ".join(parts)


def _visible_layers_text(view):
    for name in ("visible_layers", "layers_visible", "shown_layers",
                 "layer_visibility", "layers", "visible_layer_names"):
        text = _named_items(_attr(view, name))
        if text:
            return text
    hidden = _named_items(_attr(view, "hidden_layers",
                                "layers_hidden"))
    return ("hidden: " + hidden) if hidden else ""


def _scene_rows(scene):
    rows = []
    seen = set()

    def add(name, kind, camera="", section="", layers=""):
        key = (kind, name, camera, section, layers)
        if not name or key in seen:
            return
        seen.add(key)
        rows.append({
            "name": name,
            "type": kind,
            "camera": camera,
            "section_plane": section,
            "layers": layers,
        })

    # The real carrier, confirmed in the console, comes first:
    # scene.saved_views is a list of SavedView objects.  Other names
    # remain only as fallbacks for other builds, and identical rows
    # are de-duplicated above.
    for attr, kind in (("saved_views", "Scene"),
                       ("scenes", "Scene"),
                       ("saved_scenes", "Scene"),
                       ("views", "View"),
                       ("scene_tabs", "Scene tab")):
        for index, item in enumerate(_as_list(_attr(scene, attr)), 1):
            if isinstance(item, str):
                add(item, kind)
                continue
            name = _text(_attr(item, "name", "title", "label",
                               "scene_name", "view_name"))
            if not name or " object at 0x" in name:
                name = "%s %d" % (kind, index)
            add(name, kind,
                camera=_camera_text(item),
                section=_section_text(item),
                layers=_visible_layers_text(item))

    # Sheets only when the file actually carries them; an empty
    # compositions list adds no row and duplicates nothing.
    for sheet in _as_list(_attr(scene, "compositions", "sheets")):
        if isinstance(sheet, str):
            add(sheet, "Sheet")
            continue
        name = _text(_attr(sheet, "name", "title", "title_text"))
        add(name or "(unnamed sheet)", "Sheet")
    return rows


def collect_lists(scene, choices):
    """Rows per chosen section, read defensively from the scene."""
    choices = _clean_choices(choices)
    lists = {}
    if scene is None:
        return lists
    if choices["browser"]:
        lists["browser"] = _browser_rows(scene)
    if choices["layers"]:
        lists["layers"] = _layer_rows(scene)
    if choices["scenes"]:
        lists["scenes"] = _scene_rows(scene)
    return lists


def _cell(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    return "" if value is None else str(value)


def render_text(lists):
    blocks = []
    for section in SECTIONS:
        if section not in lists:
            continue
        fields = SECTION_FIELDS[section]
        rows = lists[section]
        blocks.append(SECTION_TITLES[section] + " (%d)" % len(rows))
        if not rows:
            blocks.append("  (none)")
            continue
        widths = [len(field) for field in fields]
        for row in rows:
            for index, field in enumerate(fields):
                widths[index] = max(widths[index],
                                    len(_cell(row.get(field))))
        header = "  ".join(field.ljust(widths[i])
                            for i, field in enumerate(fields))
        blocks.append(header.rstrip())
        blocks.append("  ".join("-" * widths[i]
                                 for i in range(len(fields))))
        for row in rows:
            blocks.append("  ".join(
                _cell(row.get(field)).ljust(widths[i])
                for i, field in enumerate(fields)).rstrip())
        blocks.append("")
    return "\n".join(blocks).rstrip() + "\n"


def render_csv(lists):
    fields = ["section"]
    for section in SECTIONS:
        for field in SECTION_FIELDS[section]:
            if field not in fields:
                fields.append(field)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields,
                            lineterminator="\n")
    writer.writeheader()
    for section in SECTIONS:
        for row in lists.get(section, []):
            record = {"section": SECTION_TITLES[section]}
            for field in SECTION_FIELDS[section]:
                record[field] = _cell(row.get(field))
            writer.writerow(record)
    return buffer.getvalue()


def render_markdown(lists):
    blocks = []
    for section in SECTIONS:
        if section not in lists:
            continue
        fields = SECTION_FIELDS[section]
        rows = lists[section]
        blocks.append("## %s (%d)" % (SECTION_TITLES[section],
                                      len(rows)))
        blocks.append("")
        if not rows:
            blocks.append("(none)")
            blocks.append("")
            continue
        blocks.append("| " + " | ".join(fields) + " |")
        blocks.append("| " + " | ".join("---" for _ in fields) + " |")
        for row in rows:
            cells = [_cell(row.get(field)).replace("|", "\\|")
                     for field in fields]
            blocks.append("| " + " | ".join(cells) + " |")
        blocks.append("")
    return "\n".join(blocks).rstrip() + "\n"


def render_json(lists):
    payload = {}
    for section in SECTIONS:
        if section in lists:
            payload[section] = [
                {field: row.get(field, "")
                 for field in SECTION_FIELDS[section]}
                for row in lists[section]
            ]
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


_RENDERERS = {
    "Text": render_text,
    "CSV": render_csv,
    "Markdown": render_markdown,
    "JSON": render_json,
}


def render_lists(lists, format_name):
    renderer = _RENDERERS.get(format_name, render_text)
    return renderer(lists)


# ---------------------------------------------------------------------------
# Panel and tool registration.
# ---------------------------------------------------------------------------

try:
    from tools.base import Tool
except Exception:  # outside IngeTrazo: keep the module importable
    Tool = object

_APP = None
_PANEL = None


class ExportListsTool(Tool):
    name = PLUGIN_NAME
    description = "Export browser, layer and scene lists."
    uses_snap = False

    def __init__(self):
        pass

    def on_activate(self, viewport):
        if _APP is not None and _PANEL is not None:
            try:
                _APP.show_panel(_PANEL)
            except Exception:
                pass


def _build_panel(app):
    from PySide6.QtWidgets import (
        QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
        QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton,
        QVBoxLayout, QWidget,
    )

    panel = QWidget()
    panel.setWindowTitle(PLUGIN_NAME)
    root = QVBoxLayout(panel)
    root.setContentsMargins(8, 8, 8, 8)
    root.setSpacing(6)

    status = QLabel("Choose the lists and format, then Export or Copy.")
    status.setWordWrap(True)
    root.addWidget(status)

    form = QFormLayout()
    browser_check = QCheckBox("Browser (groups and components)")
    layers_check = QCheckBox("Layers")
    scenes_check = QCheckBox("Scenes")
    form.addRow(browser_check)
    form.addRow(layers_check)
    form.addRow(scenes_check)
    format_combo = QComboBox()
    format_combo.addItems(list(FORMATS))
    form.addRow("Format", format_combo)
    root.addLayout(form)

    preview = QPlainTextEdit()
    preview.setReadOnly(True)
    preview.setMinimumHeight(220)
    root.addWidget(preview)

    action_row = QHBoxLayout()
    refresh_button = QPushButton("Refresh preview")
    export_button = QPushButton("Export...")
    copy_button = QPushButton("Copy to clipboard")
    action_row.addWidget(refresh_button)
    action_row.addWidget(export_button)
    action_row.addWidget(copy_button)
    root.addLayout(action_row)

    def current_choices():
        return _clean_choices({
            "browser": browser_check.isChecked(),
            "layers": layers_check.isChecked(),
            "scenes": scenes_check.isChecked(),
            "format": format_combo.currentText(),
        })

    def apply_choices(choices):
        choices = _clean_choices(choices)
        browser_check.setChecked(choices["browser"])
        layers_check.setChecked(choices["layers"])
        scenes_check.setChecked(choices["scenes"])
        format_combo.setCurrentText(choices["format"])

    def active_viewport():
        """Viewport of the active document, not a stale app viewport."""
        sources = [app, _resolved(getattr(app, "window", None)),
                   _resolved(getattr(app, "viewport", None))]
        for source in sources:
            if source is None:
                continue
            document = _resolved(getattr(source, "active_document",
                                         None))
            viewport = _resolved(getattr(document, "viewport", None))
            if viewport is not None and _resolved(
                    getattr(viewport, "scene", None)) is not None:
                return viewport
        return _resolved(getattr(app, "viewport", None))

    def scene():
        viewport = active_viewport()
        current = _resolved(getattr(viewport, "scene", None))
        if current is None:
            current = _resolved(getattr(viewport, "model", None))
        if current is None:
            current = _resolved(getattr(app, "scene", None))
        return current

    def document_name():
        sources = [app, _resolved(getattr(app, "window", None))]
        for source in sources:
            if source is None:
                continue
            document = _resolved(getattr(source, "active_document",
                                         None))
            name = _attr(document, "display_name", "path")
            if name:
                return str(name)
        return ""

    def build_output():
        choices = current_choices()
        if not (choices["browser"] or choices["layers"]
                or choices["scenes"]):
            return None, None, "No list chosen; tick at least one."
        current_scene = scene()
        if current_scene is None:
            return None, None, "No scene available; nothing exported."
        lists = collect_lists(current_scene, choices)
        text = render_lists(lists, choices["format"])
        counts = ", ".join(
            "%s %d" % (SECTION_TITLES[section],
                        len(lists.get(section, [])))
            for section in SECTIONS if section in lists)
        return text, choices, counts

    def refresh_preview():
        text, _choices, message = build_output()
        if text is None:
            preview.setPlainText("")
            status.setText(message)
            return
        preview.setPlainText(text)
        status.setText("Preview: " + message + ".")

    def export_file():
        text, choices, message = build_output()
        if text is None:
            status.setText(message)
            return
        extension = FORMAT_EXTENSIONS[choices["format"]]
        base = document_name()
        stem = "lists"
        if base:
            stem = base.replace("\\", "/").rsplit("/", 1)[-1]
            stem = stem.rsplit(".", 1)[0] or "lists"
        path, _filter = QFileDialog.getSaveFileName(
            panel, "Export lists", stem + "_lists" + extension,
            "List files (*%s);;All files (*)" % extension)
        if not path:
            status.setText("Export cancelled.")
            return
        try:
            with open(path, "w", encoding="utf-8",
                      newline="") as handle:
                handle.write(text)
        except Exception as error:
            QMessageBox.warning(panel, PLUGIN_NAME,
                                "Export failed. %s" % error)
            return
        preview.setPlainText(text)
        status.setText("Exported %s to %s." % (message, path))

    def copy_clipboard():
        text, _choices, message = build_output()
        if text is None:
            status.setText(message)
            return
        clipboard = QApplication.clipboard()
        if clipboard is None:
            status.setText("Clipboard unavailable; use Export instead.")
            return
        clipboard.setText(text)
        preview.setPlainText(text)
        status.setText("Copied %s to the clipboard." % message)

    refresh_button.clicked.connect(lambda _checked=False:
                                   refresh_preview())
    export_button.clicked.connect(lambda _checked=False: export_file())
    copy_button.clicked.connect(lambda _checked=False: copy_clipboard())
    for check in (browser_check, layers_check, scenes_check):
        check.toggled.connect(lambda _checked=False: refresh_preview())
    format_combo.currentTextChanged.connect(
        lambda _text="": refresh_preview())

    panel.action_buttons = {
        "refresh": refresh_button,
        "export": export_button,
        "copy": copy_button,
    }
    panel.refresh = lambda *_args: refresh_preview()
    panel.status_label = status
    panel.preview = preview
    panel.refresh_preview = refresh_preview
    apply_choices(DEFAULT_CHOICES)
    refresh_preview()
    return panel


def setup(app):
    global _APP, _PANEL
    _APP = app
    panel = _build_panel(app)
    _PANEL = panel
    dock = None
    for attempt in (
        lambda: app.add_panel(PLUGIN_NAME, panel),
        lambda: app.add_panel(PLUGIN_NAME, panel, name=PLUGIN_ID),
    ):
        try:
            dock = attempt()
            break
        except Exception:
            continue
    if dock is None:
        raise RuntimeError("Could not create the Export Lists panel.")
    _PANEL = dock
    try:
        app.add_menu_action(
            PLUGIN_NAME + "...",
            lambda _checked=False, d=dock: app.show_panel(d),
            tip="Export browser, layer and scene lists.",
        )
    except Exception:
        pass
    return dock
