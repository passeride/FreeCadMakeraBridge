"""Contribute Spinnvill commands to the CAM workbench."""
from pathlib import Path

import FreeCADGui as Gui
from .commands import register


def active_workbench_name():
    # .name() may be unavailable during a core workbench's first activation.
    active = Gui.activeWorkbench()
    for name, handler in Gui.listWorkbenches().items():
        if handler is active:
            return name
    return ''


class CAMToolbar:
    def modifyToolBars(self):
        if active_workbench_name() not in ('CAMWorkbench', 'PathWorkbench'):
            return []
        return [
            {'append': 'Makera Bridge', 'toolBar': ''},
            {'append': 'MakeraBridge_NewZ1Job', 'toolBar': 'Makera Bridge'},
            {'append': 'MakeraBridge_Prepare', 'toolBar': 'Makera Bridge'},
            {'append': 'MakeraBridge_SendOperation', 'toolBar': 'Makera Bridge'},
            {'append': 'MakeraBridge_SharedTools', 'toolBar': 'Makera Bridge'},
        ]


class NewZ1JobCommand:
    def GetResources(self):
        return {"Pixmap": "CAM_Job", "MenuText": "New Z1 Job",
                "ToolTip": "Create a CAM job with the Makera Z1 or Z1 Pro machine profile"}

    def IsActive(self):
        import FreeCAD as App
        return App.ActiveDocument is not None

    def Activated(self):
        from Path.Main.Gui import Job, JobDlg

        resources = Path(__file__).parent / "resources"
        dialog = JobDlg.JobCreate()
        dialog.setupTitle("New Makera Z1 Job")
        dialog.setupModel()
        for model, filename in (("Makera Z1", "job_Makera_Z1.json"),
                                ("Makera Z1 Pro", "job_Makera_Z1_Pro.json")):
            dialog.dialog.jobTemplate.addItem(model, str(resources / filename))
        dialog.dialog.templateGroup.setTitle("Machine profile")
        dialog.dialog.templateGroup.show()
        if dialog.exec_() == 1:
            models = dialog.getModels()
            if models:
                Job.Create([model.Name for model in models], dialog.getTemplate())


register()
Gui.addCommand("MakeraBridge_NewZ1Job", NewZ1JobCommand())
manipulator = CAMToolbar()
Gui.addWorkbenchManipulator(manipulator)
