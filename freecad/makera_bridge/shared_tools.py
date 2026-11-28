"""Versioned, portable cutter geometry. Machine T slots are deliberately local."""
import hashlib
import json
import math
from pathlib import Path
import tempfile
import uuid

SCHEMA = "openspindle-shared-tools/1"
KINDS = {"EndMill": "flat", "BallEnd": "ball", "VBit": "v-bit", "Drill": "drill"}
SHAPES = {"flat": ("endmill.fcstd", "EndMill"), "ball": ("ballend.fcstd", "BallEnd"),
          "v-bit": ("v-bit.fcstd", "VBit"), "drill": ("drill.fcstd", "Drill")}


def validate_presets(entry):
    presets = entry.get("presets", [])
    if not isinstance(presets, list) or len(presets) > 1000:
        raise ValueError("Invalid cutting presets.")
    ids = set()
    for p in presets:
        if not isinstance(p, dict):
            raise ValueError("Invalid cutting preset.")
        for key in ("id", "name", "material"):
            if not isinstance(p.get(key), str) or not 0 < len(p[key]) <= 200:
                raise ValueError("Invalid preset " + key)
        if p["id"] in ids:
            raise ValueError("Duplicate preset ID.")
        ids.add(p["id"])
        for key, maximum in (("rpm", 100000), ("feedRate", 100000), ("plungeFeed", 100000),
                             ("stepdown", 1000), ("stepover", 1000)):
            value = p.get(key)
            if value is None and key in ("stepdown", "stepover"):
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 < value <= maximum:
                raise ValueError("Invalid preset " + key)
        if p.get("stepdown") is not None and p["stepdown"] > entry["fluteLength"]:
            raise ValueError("Preset stepdown exceeds cutting length.")
        if p.get("stepover") is not None and p["stepover"] > entry["diameter"]:
            raise ValueError("Preset stepover exceeds diameter.")
    return presets


def freecad_presets(entry):
    """FreeCAD 26.3+ stores engineering values as top-level FCTB presets.
    Raw portable presets remain in OpenSpindleSharedEntry, including Ap/Ae.
    """
    result = []
    for p in validate_presets(entry):
        notes = ["Conservative starting point; verify material, tooling and setup."]
        for key, label in (("stepdown", "Axial stepdown"), ("stepover", "Radial stepover")):
            if p.get(key) is not None:
                notes.append(f"{label}: {p[key]} mm (set in CAM operation).")
        result.append({
            "name": p["name"], "material_hint": {"uuid": None, "name": p["material"]},
            "op_type_hint": None, "surface_speed": math.pi * entry["diameter"] * p["rpm"] / 1000,
            "chipload": p["feedRate"] / (p["rpm"] * entry["flutes"]),
            "vert_feed_ratio": p["plungeFeed"] / p["feedRate"], "notes": " ".join(notes),
        })
    return result


def validate_entry(entry):
    uuid.UUID(entry["id"])
    if len(entry.get("revision", "")) != 64 or any(c not in "0123456789abcdef" for c in entry["revision"]):
        raise ValueError("Invalid tool revision.")
    if entry.get("kind") not in SHAPES or not isinstance(entry.get("name"), str) or not 0 < len(entry["name"]) <= 200:
        raise ValueError("Unsupported tool type or name.")
    for key, maximum in (("diameter", 1000), ("shankDiameter", 1000), ("fluteLength", 10000), ("overallLength", 10000)):
        value = entry.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 < value <= maximum:
            raise ValueError("The tool is missing a valid " + key)
    flutes = entry.get("flutes")
    if isinstance(flutes, bool) or not isinstance(flutes, int) or not 1 <= flutes <= 100:
        raise ValueError("Invalid flute count.")
    for key, maximum in (("tipDiameter", 1000), ("pointAngle", 180)):
        value = entry.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or value > maximum):
            raise ValueError("Invalid " + key)
    if entry["kind"] == "v-bit" and (entry.get("tipDiameter") is None or not entry.get("pointAngle")):
        raise ValueError("V-bits require a tip diameter and full included angle.")
    if entry["fluteLength"] > entry["overallLength"] or (entry.get("tipDiameter") or 0) > entry["diameter"]:
        raise ValueError("Inconsistent tool dimensions.")
    for key in ("manufacturer", "productId"):
        if entry.get(key) is not None and (not isinstance(entry[key], str) or len(entry[key]) > 200):
            raise ValueError("Invalid " + key)
    validate_presets(entry)
    return entry


def read_library(path):
    path = Path(path)
    if path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("The library exceeds 16 MiB.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA or data.get("units") != "mm":
        raise ValueError("Unknown library format or units.")
    tools = data.get("tools")
    if not isinstance(tools, list) or len(tools) > 10000:
        raise ValueError("Invalid tool list.")
    for tool in tools:
        validate_entry(tool)
    if len({tool["id"] for tool in tools}) != len(tools):
        raise ValueError("Duplicate tool IDs.")
    return tools


def install_library(entries, destination):
    """Create an immutable new library revision; loaded CAM tools are never replaced."""
    destination = Path(destination).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="Spinnvill-", dir=destination))
    try:
        bits = root / "Bit"
        libraries = root / "Library"
        bits.mkdir()
        libraries.mkdir()
        library = {"version": 1, "label": "Spinnvill shared tools", "tools": []}
        for index, entry in enumerate(entries):
            validate_entry(entry)
            shape, shape_type = SHAPES[entry["kind"]]
            parameters = {"Diameter": f'{entry["diameter"]} mm', "ShankDiameter": f'{entry["shankDiameter"]} mm',
                          "CuttingEdgeHeight": f'{entry["fluteLength"]} mm', "Length": f'{entry["overallLength"]} mm', "Units": "Metric"}
            if entry["tipDiameter"] is not None:
                parameters["TipDiameter"] = f'{entry["tipDiameter"]} mm'
            if entry["pointAngle"] is not None:
                key = "CuttingEdgeAngle" if entry["kind"] == "v-bit" else "TipAngle"
                parameters[key] = f'{entry["pointAngle"]} °'
            bit = {"version": 2, "name": entry["name"], "shape": shape, "shape-type": shape_type,
                   "parameter": parameters, "attribute": {"Flutes": str(entry["flutes"]),
                   "OpenSpindleSharedId": entry["id"], "OpenSpindleSharedRevision": entry["revision"],
                   "OpenSpindleSharedEntry": json.dumps(entry, ensure_ascii=False, separators=(",", ":"))}}
            native_presets = freecad_presets(entry)
            if native_presets:
                bit["presets"] = native_presets
            name = entry["id"] + ".fctb"
            (bits / name).write_text(json.dumps(bit, ensure_ascii=False, indent=2), encoding="utf-8")
            library["tools"].append({"nr": index + 1, "path": name})
        target = libraries / "Spinnvill.fctl"
        target.write_text(json.dumps(library, ensure_ascii=False, indent=2), encoding="utf-8")
        return target
    except Exception:
        import shutil
        shutil.rmtree(root)
        raise


def _value(tool, name):
    value = getattr(tool, name, None)
    return getattr(value, "Value", value)


def from_controller(controller):
    tool = controller.Tool
    kind = KINDS.get(str(getattr(tool, "ShapeType", "")))
    if kind is None:
        raise ValueError(tool.Label + ": unsupported shape " + str(getattr(tool, "ShapeType", "")))
    identity = str(getattr(tool, "OpenSpindleSharedId", "")) or str(uuid.uuid4())
    entry = {"id": identity, "name": tool.Label, "kind": kind,
             "diameter": _value(tool, "Diameter"), "shankDiameter": _value(tool, "ShankDiameter"),
             "fluteLength": _value(tool, "CuttingEdgeHeight"), "overallLength": _value(tool, "Length"),
             "flutes": int(_value(tool, "Flutes") or 0),
             "tipDiameter": _value(tool, "TipDiameter") if kind == "v-bit" else None,
             "pointAngle": None, "manufacturer": None, "productId": None}
    if kind == "v-bit":
        entry["pointAngle"] = _value(tool, "CuttingEdgeAngle")
    elif kind == "drill":
        entry["pointAngle"] = _value(tool, "TipAngle")
    try:
        previous = json.loads(str(getattr(tool, "OpenSpindleSharedEntry", "")))
    except (ValueError, TypeError):
        previous = {}
    entry["manufacturer"] = previous.get("manufacturer")
    entry["productId"] = previous.get("productId")
    # Preserve portable material presets when re-exporting imported tools.
    if "presets" in previous:
        entry["presets"] = previous["presets"]
    before = {key: value for key, value in previous.items() if key != "revision"}
    if before == entry:
        entry["revision"] = previous["revision"]
    else:
        entry["revision"] = hashlib.sha256(json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    validate_entry(entry)
    for name, value in (("OpenSpindleSharedId", identity), ("OpenSpindleSharedRevision", entry["revision"]),
                        ("OpenSpindleSharedEntry", json.dumps(entry, ensure_ascii=False, separators=(",", ":")))):
        if name not in tool.PropertiesList:
            tool.addProperty("App::PropertyString", name, "Spinnvill")
        setattr(tool, name, value)
    return entry


class SharedToolsCommand:
    def GetResources(self):
        return {"Pixmap": "CAM_ToolLibraryEdit", "MenuText": "Shared Spinnvill Tools",
                "ToolTip": "Import a tool library or export tools from the CAM job"}

    def IsActive(self):
        return True

    def Activated(self):
        import FreeCAD as App
        import FreeCADGui as Gui
        from PySide import QtWidgets
        from .commands import get_job
        parent = Gui.getMainWindow()
        try:
            action, ok = QtWidgets.QInputDialog.getItem(parent, "Shared Tool Library", "Action", ["Import from Spinnvill", "Export Job Tools", "Import from Host", "Publish Job Tools to Host"], 0, False)
            if not ok:
                return
            if action in ("Import from Host", "Publish Job Tools to Host"):
                from .remote import settings, request
                from .commands import preferences
                address, key = settings(preferences())
                remote, etag = request(address, key, "/api/tools")
                if remote.get("schema") != SCHEMA or remote.get("units") != "mm" or not isinstance(remote.get("tools"), list) or len(remote["tools"]) > 10000:
                    raise ValueError("Unknown library format from the host.")
                for tool in remote["tools"]:
                    validate_entry(tool)
                if action.startswith("Import"):
                    destination = QtWidgets.QFileDialog.getExistingDirectory(parent, "Select a folder for the new library revision")
                    if not destination:
                        return
                    target = install_library(remote["tools"], destination)
                    QtWidgets.QMessageBox.information(parent, "Shared Tools", "Add the library in FreeCAD:\n" + str(target))
                    return
                job = get_job(App.ActiveDocument, Gui.Selection.getSelection())
                merged = {tool["id"]: tool for tool in remote["tools"]}
                for controller in job.Tools.Group:
                    entry = from_controller(controller)
                    previous = merged.get(entry["id"])
                    if previous and previous != entry:
                        answer = QtWidgets.QMessageBox.question(parent, "Modified Tool", "Replace the host definition for " + entry["name"] + "?", QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
                        if answer != QtWidgets.QMessageBox.Yes:
                            continue
                    merged[entry["id"]] = entry
                payload = json.dumps({"schema": SCHEMA, "units": "mm", "tools": list(merged.values())}, ensure_ascii=False, separators=(",", ":")).encode()
                request(address, key, "/api/tools", "PUT", payload, etag)
                return
            if action.startswith("Import"):
                source, _ = QtWidgets.QFileDialog.getOpenFileName(parent, "Select library", "", "Spinnvill (*.osptools)")
                if not source:
                    return
                destination = QtWidgets.QFileDialog.getExistingDirectory(parent, "Select a FreeCAD tool folder for the new library revision")
                if not destination:
                    return
                target = install_library(read_library(source), destination)
                QtWidgets.QMessageBox.information(parent, "Shared Tools", "The new library was saved. Add it to the FreeCAD tool library:\n" + str(target))
            else:
                if App.ActiveDocument is None:
                    raise ValueError("Open a CAM job first.")
                job = get_job(App.ActiveDocument, Gui.Selection.getSelection())
                entries = []
                failures = []
                for controller in job.Tools.Group:
                    try:
                        entry = from_controller(controller)
                        if not any(item["id"] == entry["id"] for item in entries):
                            entries.append(entry)
                    except (ValueError, AttributeError, TypeError) as exc:
                        failures.append(str(exc))
                if not entries:
                    raise ValueError("No supported tools.\n" + "\n".join(failures))
                destination, _ = QtWidgets.QFileDialog.getSaveFileName(parent, "Export library", "Spinnvill.osptools", "Spinnvill (*.osptools)")
                if not destination:
                    return
                if not destination.lower().endswith(".osptools"):
                    destination += ".osptools"
                from .commands import atomic_text
                atomic_text(Path(destination), json.dumps({"schema": SCHEMA, "units": "mm", "tools": entries}, ensure_ascii=False, indent=2))
                if failures:
                    QtWidgets.QMessageBox.warning(parent, "Not Exported", "\n".join(failures))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(parent, "Shared Tool Library", str(exc))
