"""Exercise student provenance labels with representative API states, without WebGL."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest


PAGE = Path(__file__).resolve().parents[1] / "frontend-samples" / "student.html"


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to execute frontend label tests.")
class StudentProvenanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = PAGE.read_text(encoding="utf-8")
        # Parse the entire production script, then run its pure label helpers.
        # No alternate implementation of the source classification is used here.
        harness = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(0, 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
new vm.Script(script);
const helpers = script.split('// ---------- data provenance ----------')[1]
                      .split('// ---------- end data provenance ----------')[0];
const context = vm.createContext({});
vm.runInContext(helpers, context);
const values = vm.runInContext(`({
  simulated: sourceLabel({areas: [{live: false}, {live: false}]}),
  cameras: sourceLabel({areas: [{live: true}, {live: true}]}),
  mixed: sourceLabel({areas: [{live: true}, {live: false}]}),
  unavailable: sourceLabel({areas: []}),
  demo: sourceLabel({demo: true, areas: [{live: true}]}),
  demoBuildingOffline: sourceLabel({demo: true, areas: [{live: false}]}),
  demoOffline: areaSourceLabel({kind: 'test', live: false}),
  demoReporting: areaSourceLabel({kind: 'test', live: true}),
  areaSim: areaSourceLabel({kind: 'study', live: false}),
  areaCamera: areaSourceLabel({kind: 'study', live: true}),
  future: historySourceLabel({when: 'future'}),
  past: historySourceLabel({when: 'past'}),
  now: historySourceLabel({when: 'now'})
})`, context);
process.stdout.write(JSON.stringify(values));
"""
        result = subprocess.run(
            [shutil.which("node"), "-e", harness], input=cls.html,
            text=True, capture_output=True, check=True, timeout=20,
        )
        cls.labels = json.loads(result.stdout)

    def test_simulated_building_is_explicit_and_not_a_camera_reading(self):
        self.assertEqual(self.labels["simulated"], "Simulated")
        self.assertEqual(self.labels["areaSim"], "Simulated occupancy")

    def test_mixed_building_is_not_classified_as_all_camera_data(self):
        self.assertEqual(self.labels["mixed"], "Mixed camera + simulated")
        self.assertEqual(self.labels["cameras"], "Camera readings")
        self.assertEqual(self.labels["unavailable"], "No data")

    def test_reading_freshness_does_not_claim_live_camera_footage(self):
        for name in ("demo", "demoReporting", "areaCamera"):
            self.assertIn("live or prerecorded", self.labels[name])
        self.assertEqual(self.labels["demoOffline"], "Demo feed offline")
        self.assertEqual(self.labels["demoBuildingOffline"], "Demo feed offline")
        self.assertIn("pin.title = `${b.name}: ${sourceLabel(b)}", self.html)

    def test_chart_distinguishes_simulation_from_observed_history(self):
        self.assertEqual(self.labels["future"], "Simulated typical")
        for name in ("past", "now"):
            self.assertIn("may include simulated counts", self.labels[name])
        self.assertIn("not predictions", self.html)

    def test_page_explains_connection_and_api_source_limitations(self):
        self.assertIn("Connected<span", self.html)
        self.assertNotIn("`Live<span", self.html)
        self.assertNotIn("Counted live by camera", self.html)
        self.assertIn("not verified as live activity", self.html)
        self.assertIn("Simulated comparison:", self.html)
        self.assertIn("comparison may include simulated history", self.html)
        self.assertNotIn("Mixed demo history", self.html)


if __name__ == "__main__":
    unittest.main()
