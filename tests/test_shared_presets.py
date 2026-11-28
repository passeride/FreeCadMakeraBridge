import json
import math
from pathlib import Path
import tempfile
import unittest
from freecad.makera_bridge.shared_tools import freecad_presets, install_library, validate_entry


class SharedPresetTests(unittest.TestCase):
    def entry(self):
        return dict(id="dba17a0f-3693-50ea-9d9e-790a59562d8f", revision="a"*64,
                    name="Dreanique", kind="flat", diameter=2, shankDiameter=3.175,
                    fluteLength=6, overallLength=38, flutes=1, tipDiameter=None,
                    pointAngle=None, manufacturer="Dreanique", productId="DSP1F-D2.0-L06",
                    presets=[dict(id="wood", name="Wood", material="Wood", rpm=12000,
                                  feedRate=400, plungeFeed=100, stepdown=.6, stepover=.8)])

    def test_native_presets(self):
        e = self.entry()
        p = freecad_presets(e)[0]
        self.assertAlmostEqual(p["surface_speed"], math.pi*2*12)
        self.assertAlmostEqual(p["chipload"], 400/12000)
        self.assertEqual(p["vert_feed_ratio"], .25)
        with tempfile.TemporaryDirectory() as folder:
            lib = install_library([e], folder)
            data = json.loads((lib.parent.parent/"Bit"/(e["id"]+".fctb")).read_text())
            self.assertEqual(data["presets"], [p])
            self.assertEqual(json.loads(data["attribute"]["OpenSpindleSharedEntry"])["presets"], e["presets"])

    def test_legacy_and_bad_values(self):
        e = self.entry()
        e.pop("presets")
        self.assertEqual(freecad_presets(e), [])
        e = self.entry()
        e["presets"][0]["rpm"] = 0
        with self.assertRaises(ValueError):
            validate_entry(e)
