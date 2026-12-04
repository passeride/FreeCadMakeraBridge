# FreeCAD Makera Bridge

FreeCAD CAM macro: [FreeCAD_SendToCommunity.FCMacro](FreeCAD_SendToCommunity.FCMacro).

Export G-code using your configured Makera Z1 Machine postprocessor. The macro writes a local `.nc` and optionally a JSON request in `~/Documents/Carvera-FreeCAD-Inbox` for a source-built Carvera Community Controller inbox consumer. The standard Controller executable cannot consume requests without the optional source modification. No machining is started automatically.

## Installation

Copy the `.FCMacro` file to FreeCAD's macro directory (Macro → Macros). Run it with your CAM Job selected. Automatic upload is OFF by default. For manual upload, use Controller's Upload and Select command.

For automatic upload, use the source-built [passeride/Carvera_Controller](https://github.com/passeride/Carvera_Controller) fork. The optional bridge is now included in `main` and is disabled unless you enable it. See the [Controller setup guide](https://github.com/passeride/Carvera_Controller/blob/main/docs/freecad-bridge.md).

Launch the Controller from the same Windows account as FreeCAD, with the environment variable `FREECAD_BRIDGE_ENABLED=1`. In PowerShell:

~~~powershell
$env:FREECAD_BRIDGE_ENABLED = "1"
poetry run python -m carveracontroller
~~~

If the inbox is not the default `%USERPROFILE%\Documents\Carvera-FreeCAD-Inbox`, set `FREECAD_BRIDGE_INBOX` to the exact same directory configured in the FreeCAD macro. The standard released Controller executable still does not include the bridge.

In FreeCAD, tick **Automatic upload** to queue the file. This is a local filesystem queue, not an HTTP API; a queued request is not proof that Z1 has received the file.

Status files: `.request.json` pending, `.processing.json` claimed, `.done.json` upload acknowledged, `.failed.json` failed or timed out. A timeout does not prove the CNC lacks the file. Check the machine file list before retrying.

Review G-code, work offsets, tool clearance, and Scan Machining Area before manually starting the machine.

## Addon Manager

Add this repository as a custom repository in **Tools → Addon Manager**.
Install or update **FreeCADMakeraBridge** from the default branch and restart
FreeCAD 26.3 or later. In CAM, use **New Z1 Job** to open the normal model picker
and choose **Makera Z1** (default) or **Makera Z1 Pro** under **Machine profile**.
Both use the bundled three-axis post. The **Makera Bridge - Z1** tool library is
also installed.

Set up the stock, work origin and tool in FreeCAD. Use **Send Job to Spinnvill** or select an active operation and use **Send Operation to Spinnvill**. Spinnvill is installed separately and can be located the
first time you send a job. The bundled post also works with FreeCAD's normal
**Post** command. See the [installation and upgrade guide](docs/addon-manager.md).

## Spinnvill: Prepare on Z1

Download the installation ZIP from the PR's **Handoff tests** Actions run
(artifact **FreeCADMakeraBridge-install**), then extract the whole ZIP.
In FreeCAD open **Macro → Macros**, browse to the extracted folder and run
`Install_FreeCADMakeraBridge.FCMacro`. Choose **Install / Update**.
The installer uses FreeCAD's configured macro directory and needs no admin rights.
Run `Klargjor_pa_Z1` from the normal macro list afterwards. You can attach this
stable launcher to a toolbar through FreeCAD's macro customization.

For updates, close other FreeCAD windows, download and extract the new package,
then run its installer again. Runtime files are installed together in a versioned
folder and activated with one atomic pointer change. The previous version is
retained. **Roll Back to Previous Version** restores it. Exported jobs and FreeCAD
preferences (Spinnvill path and export directory) are kept. No network updater
runs inside FreeCAD. See [installation and updates](docs/installation.md).

Select your CAM Job and run `Klargjor_pa_Z1`. If Spinnvill is unconfigured
or missing, use **Locate Spinnvill…** to locate it, or choose
**Export file only** to open the export folder instead. On macOS select the
`.app` bundle. The selected executable path is remembered.

Requires FreeCAD's Machine-based CAM `export2` API and a configured Makera
postprocessor. Legacy FreeCAD 1.1 jobs are not supported by this macro.
Spinnvill must support opening NC files from the OS/command line. At review
time main supported Windows, but release v0.3.0 had macOS assets only; use a
compatible build rather than assuming every published version has this support.

The macro recomputes and blocks objects still marked invalid/error/touched,
exports one complete program (at most 10 MiB), and stores the post output
with a bridge-owned `handoff.json` in a unique snapshot directory.
The bridge adds tool comments when the post supplies none.
A persistent source ID is added to the CAM Job; save the FreeCAD document to
retain it. A copied Job receives a new ID when a duplicate is detected.
The full NC SHA-256 is the **program revision**, not a revision of stock,
fixtures or the whole CAD model. Each export also has a unique snapshot ID.
The manifest records source identity, operation names, postprocessor name and
FreeCAD version. It is local traceability metadata; Spinnvill does not consume
this sidecar or acknowledge it. The executable is launched without a shell.

If opening fails FreeCAD shows where to find the export for manual import.
Check tools, stock and work origin in OpenSpindle. Geometry/fixtures,
stock markers, tool-library synchronization and update-in-place are not
implemented. No work offsets are sent and no machine connection is opened.
There is no automatic machining start.

See [design vision](docs/design-vision.md) and
[delivery status and acceptance runbook](docs/openspindle-integration.md).

Offline tests: `python -m unittest discover -s tests -v`.


### When Spinnvill is missing

Before recomputing or exporting, the macro checks that the selected receiver
exists and can be launched. An empty, removed or invalid application path offers
**Locate Spinnvill…**, **Open download page**, **Export file only**, and Cancel.
Find checks common Windows/macOS locations and PATH before opening a file picker
(on macOS, a directory picker for the .app bundle). The official releases page
opens only on request; the addon never downloads or installs OpenSpindle.
Closing the prompt cancels without exporting or changing the Job source ID.
Export-only remains available with no receiver installed. If the application
disappears or fails to launch after export, the NC snapshot remains available.
Availability does not certify app identity/version or successful import.

### Spinnvill naming and compatibility

The addon uses English UI labels and the Spinnvill product name. Existing OpenSpindle executables remain supported. Preference keys, document and tool identity properties, legacy macro filenames and the `.osptools` / `.ospjob` wire formats are retained for compatibility. New shared libraries are named `Spinnvill.fctl`.

### Material cutting presets

The existing `.osptools` schema accepts optional `presets` on each cutter (id, name, material, rpm, feedRate, plungeFeed, stepdown, stepover; feeds in mm/min and depths in mm). Imports write FreeCAD 26.3+ native FCTB `presets` with surface speed, feed per tooth and vertical feed ratio. Choose the material preset in the Tool Controller F&S dialog and review it before applying. Axial and radial depths are included in preset notes and original portable metadata; set them in each CAM operation manually. Imported portable presets are preserved on re-export; editing native FreeCAD presets is not a bidirectional sync. Existing files without presets remain valid.
