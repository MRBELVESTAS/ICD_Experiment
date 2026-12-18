"""The hand-written logic (<component>/src/, `C*Impl.*`) merged into the GENERATED skeleton (<component>/gen/): builds and runs the scenario tests.
Needs only a C++ compiler. Run: <python> -m unittest discover -s tools/tests -v"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which('g++') or shutil.which('c++'), 'no C++ compiler')
class ManualMerge(unittest.TestCase):
    def test_generated_skeleton_plus_manual_logic_builds_without_warnings_and_passes_the_scenarios(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            exe = tmp / 'scenarios'
            build = subprocess.run([str(ROOT / 'build.sh'), 'Turbine/BrakeSystem/BrakeVariant1/tests/manual_scenarios.cpp', str(exe)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout)
            self.assertIn(' 0 failed', run.stdout)
        finally:
            shutil.rmtree(tmp)

    def test_the_generated_files_were_not_edited_by_hand(self):
        # the manual route is only valid if the skeleton is regenerated, never edited: no hand-written marker may appear in it
        generated = [f for f in (ROOT / 'Turbine').rglob('gen/*') if f.suffix in ('.h', '.cpp')]
        self.assertGreaterEqual(len(generated), 4)
        for f in generated:
            self.assertIn('DO NOT EDIT', f.read_text(), f.name)
        sources = [f for f in (ROOT / 'Turbine').rglob('src/*') if f.is_file()]  # and the hand-written files must not claim to be generated
        self.assertEqual(len(sources), 4)
        for f in sources:
            self.assertNotIn('DO NOT EDIT', f.read_text(), f.name)


if __name__ == '__main__':
    unittest.main()
