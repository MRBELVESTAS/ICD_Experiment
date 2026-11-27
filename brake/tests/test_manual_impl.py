"""The hand-written logic (next to it, `C*Impl.*`) merged into the GENERATED skeleton (Turbine/): builds and runs the scenario tests.
Needs only a C++ compiler. Run: <python> -m unittest tests.test_manual_impl -v"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('g++') or shutil.which('c++'), 'no C++ compiler')
class ManualMerge(unittest.TestCase):
    def test_generated_skeleton_plus_manual_logic_builds_without_warnings_and_passes_the_scenarios(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            exe = tmp / 'scenarios'
            build = subprocess.run([str(ROOT / 'build.sh'), 'tests/manual_scenarios.cpp', str(exe)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout)
            self.assertIn(' 0 failed', run.stdout)
        finally:
            shutil.rmtree(tmp)

    def test_the_generated_files_were_not_edited_by_hand(self):
        # the manual route is only valid if the skeleton is regenerated, never edited: no hand-written marker may appear in it
        generated = [f for f in (ROOT / 'Turbine').rglob('C*.cpp') if not f.name.endswith('Impl.cpp')]
        self.assertEqual(len(generated), 2)
        for f in generated:
            self.assertIn('DO NOT EDIT', f.read_text(), f.name)
        for f in (ROOT / 'Turbine').rglob('C*Impl.*'):  # and the hand-written files must not claim to be generated
            self.assertNotIn('DO NOT EDIT', f.read_text(), f.name)


if __name__ == '__main__':
    unittest.main()
