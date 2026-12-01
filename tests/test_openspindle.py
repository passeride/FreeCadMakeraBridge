import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from freecad.makera_bridge import commands as bridge


class HandoffTests(unittest.TestCase):
    def test_default_job_uses_document_and_single_operation(self):
        source = {'job_label': 'Job (001)', 'document_label': 'Skilt til André',
                  'operations': [{'label': 'V-Carve'}]}
        with tempfile.TemporaryDirectory() as folder:
            nc, _ = bridge.publish(folder, 'G1X1', source)
            self.assertEqual(nc.name, 'Skilt til André - V-Carve.nc')
        source['operations'].append({'label': 'Profil'})
        self.assertEqual(bridge.export_label(source), 'Skilt til André')
        self.assertEqual(bridge.export_label({**source, 'job_label': 'Finish pass'}), 'Finish pass')

    def test_tool_comments_keep_native_markers_and_motion_bytes(self):
        tool = SimpleNamespace(Label='Chamfer bit 90° × 0.1 mm tip', ShapeType='VBit',
                               Diameter=SimpleNamespace(Value=3.175), TipDiameter=0.1,
                               CuttingEdgeAngle=90)
        controller = SimpleNamespace(Tool=tool, ToolNumber=2)
        code = '%\r\nG20\r\nT2 M6\r\nG1 X1\r\n%\r\n'
        marked = bridge.with_tool_comments(code, [controller, controller])
        self.assertEqual(marked.count('@FC|TOOL|'), 1)
        self.assertIn('number=2|unit=mm|type=VBit', marked)
        self.assertIn('name=Chamfer bit 90° × 0.1 mm tip', marked)
        self.assertIn('diameter=3.175|tipdiameter=0.1|cuttingedgeangle=90', marked)
        lines = marked.splitlines(keepends=True)
        self.assertEqual(lines[0] + ''.join(lines[2:]), code)
        self.assertEqual(bridge.with_tool_comments(marked, [controller]), marked)

    def test_snapshot_preserves_code_and_revision_without_overwriting(self):
        with tempfile.TemporaryDirectory() as folder:
            code = '(tabs)\nG21\nG1X1Z0.5\nG1X2Z-1\n'
            source = {'job_label': '../Profil æ', 'id': 'stable-job'}
            a, ma = bridge.publish(folder, code, source)
            b, mb = bridge.publish(folder, code, source)
            self.assertNotEqual(a, b)
            self.assertEqual(a.read_text(), code)
            self.assertEqual(ma['program']['sha256'], mb['program']['sha256'])
            self.assertEqual(json.loads((a.parent/'handoff.json').read_text(encoding='utf-8'))['status'], 'exported_locally')
            self.assertEqual(a.parent.parent, Path(folder).resolve())
            self.assertFalse(list(Path(folder).glob('.export-*')))
            _, changed = bridge.publish(folder, code+'G1X3\n', source)
            self.assertNotEqual(ma['program']['sha256'], changed['program']['sha256'])

    def test_comments_and_empty_or_oversized_programs_are_rejected(self):
        for code in ['', '(G1 X1)\n;G0', 'G10L2P0X0', 'G1X1\n'+' '*bridge.MAX_BYTES]:
            with self.assertRaises(ValueError):
                bridge.validate_nc(code)

    def test_oversized_bundle_keeps_nc_in_one_snapshot(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge, 'MAX_BUNDLE_BYTES', 128):
            nc, manifest = bridge.publish(folder, 'G1X1', {'job_label': 'test'}, ({'name': 'fixture'}, {}, {}))
            self.assertEqual(nc.suffix, '.nc')
            self.assertEqual(nc.read_bytes(), b'G1X1')
            self.assertEqual(set(nc.parent.iterdir()), {nc, nc.parent / 'handoff.json'})
            self.assertEqual(list(Path(folder).iterdir()), [nc.parent])
            self.assertIn('64 MiB', manifest['reference_warning'])
            self.assertNotIn('display_bundle', manifest)

    def test_shell_characters_are_one_literal_argument(self):
        with tempfile.TemporaryDirectory() as folder:
            executable = Path(folder)/'OpenSpindle app.exe'
            executable.touch()
            nc = Path(folder)/'job ; $(danger).nc'
            nc.write_text('G1X1')
            process = Mock()
            bridge.launch(executable, nc, platform='win32', popen=process)
            process.assert_called_once_with([str(executable.resolve()), str(nc.resolve())], shell=False)

    def test_missing_app_keeps_export_available(self):
        with tempfile.TemporaryDirectory() as folder:
            nc, _ = bridge.publish(folder, 'G1X1', {'job_label': 'test'})
            with self.assertRaises(ValueError):
                bridge.launch(Path(folder)/'missing', nc)
            self.assertTrue(nc.exists())

    def test_failed_snapshot_write_leaves_no_partial_export(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(Path, 'write_text', side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    bridge.publish(folder, 'G1X1', {'job_label': 'test'})
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_source_id_persists_and_copied_jobs_get_a_new_identity(self):
        class Job:
            def addProperty(self, *args):
                self.PropertiesList.append(args[1])
                self.OpenSpindleSourceId = ''
        doc = SimpleNamespace(Label='part', FileName='', Objects=[])
        job = Job()
        job.Document = doc
        job.PropertiesList = []
        job.Name = 'Job'
        job.Label = 'Pocket'
        job.Operations = SimpleNamespace(Group=[])
        doc.Objects = [job]
        first = bridge.source_metadata(job, 'makera', ['26', '3'], [])
        self.assertEqual(first['id'], bridge.source_metadata(job, 'makera', [], [])['id'])
        self.assertFalse(first['document_saved'])
        duplicate = SimpleNamespace(OpenSpindleSourceId=first['id'])
        doc.Objects.append(duplicate)
        self.assertNotEqual(first['id'], bridge.source_metadata(job, 'makera', [], [])['id'])

    def test_mac_bundle(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder)/'OpenSpindle.app'
            (app/'Contents'/'MacOS').mkdir(parents=True)
            nc = Path(folder)/'job.nc'; nc.touch()
            process = Mock()
            bridge.launch(app, nc, platform='darwin', popen=process)
            process.assert_called_once_with(['/usr/bin/open', '-a', str(app.resolve()), str(nc.resolve())], shell=False)

    def test_recompute_errors_block_export(self):
        obj = Mock(Label='Pocket', State=['Invalid'])
        job = Mock(); job.Document.Objects = [obj]
        with self.assertRaises(ValueError):
            bridge.check_job(job)
        job.Document.recompute.assert_called_once()


if __name__ == '__main__':
    unittest.main()
