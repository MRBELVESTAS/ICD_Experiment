"""EXPERIMENT: does the code generated from Behavior.kdl behave like the runtime logic it was merged from?

Builds the REAL generated CBrakeVariant1 (Turbine/BrakeVariant1) and runs it next to an exact C++ port of the original logic:
  * BrakeActualState HSM  (BrakeVariant1.cpp BrakeActualState*_entry/_scan)  - the one machine attached to the component
  * BrakePressureTooHigh supervision (SuperviseHighBrakePressure + BrakePressureHighMonitor) - an approximated supervision
Differences are asserted, not hidden: each assertion documents a known gap of the behaviour language.
Run: <python with ckdl+jinja2> -m unittest tests.test_behavior_experiment -v   (needs only a C++ compiler)
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

STUBS = r'''
#pragma once
#include "dao/component_base.h"
// Foreign legacy types the generated code names but this repo does not define (see Brake-ICD-Behavior-Experiment.md, issue C2).
namespace halo { namespace si { using angular_velocity = double; using speed = double; using volume_flow_rate = double; } }
namespace Turbine { enum EProdCtrlMainState { eProdCtrlMainState_Initializing }; }
namespace OperationManager { enum EMainCommandType { NoneCmd }; }
enum EAcousticSignallingRequest { eDeactivateSignalReq, eCautionSignalReq };
namespace SubOprCtrl { struct COprState {}; }
'''

MAIN = r'''
#include "stubs.h"
#include <cstdio>
#include <vector>
#include "Turbine/BrakeVariant1/CBrakeVariant1/CBrakeVariant1.h"
using Comp = Turbine::BrakeVariant1::CBrakeVariant1::CBrakeVariant1;
namespace B = Turbine::BrakeVariant1;

struct Probe : Comp {
    using Comp::Comp;
    void press(double v) { dao::bus::instance().publish("BrakePress", &v); }
    B::BrakeState state() { return m_BrakeStatus.get().BrakeState; }
    bool applied() { return m_BrakeStatus.get().BrakeFeedbackApplied; }
    bool released() { return m_BrakeStatus.get().BrakeFeedbackReleased; }
    bool led() { return m_ModeSelectorLEDFlashingRequest.get(); }
    bool motor() { return m_MotorModeAllowed.get(); }
    bool tooHigh() { return m_alarm_BrakePressureTooHigh.active(); }
    bool worn() { return m_alarm_BrakeWorn.active(); }
    bool cb1() { return m_alarm_BrakeApplyValve1CBActivated.active(); }
};

// ---- exact port of the runtime BrakeActualState HSM (BrakeVariant1.cpp:BrakeActualState*) ----
struct RefActual {
    enum S { Undefined, Released, Applied } s = Undefined;
    bool fbApplied = false, fbReleased = false, led = true, motor = false;   // entry of Undefined (runs in Active())
    int  state = 0;                                                           // 0 InTransition 1 Applied 2 Released
    double AP, APH, RP, RPH;
    void enter() {
        switch (s) {
        case Undefined: fbApplied = false; fbReleased = false; state = 0; led = true;  motor = false; break;
        case Released:  fbApplied = false; fbReleased = true;  state = 2; led = false; motor = true;  break;
        case Applied:   fbApplied = true;  fbReleased = false; state = 1; led = true;  motor = false; break;
        }
    }
    void scan(double p, bool valid) {
        S n = s;
        switch (s) {
        case Undefined:
            if (p > AP + APH && valid) n = Applied; else if (p < RP - RPH && valid) n = Released; break;
        case Released: if (p > RP || !valid) n = Undefined; break;
        case Applied:  if (p < AP || !valid) n = Undefined; break;
        }
        if (n != s) { s = n; enter(); }
    }
};

// ---- port of SuperviseHighBrakePressure + BrakePressureHighMonitor (bam::ConditionMonitor semantics ASSUMED: library not in the repo):
//      eError above High, eOkImmediate below High-Hyst, eUnchanged between; Error() is true once eError persisted for `delay`.
struct RefHigh {
    double High, Hyst, delay, t = 0; bool err = false, cond = false;
    void scan(double p, double dt) {
        if (p > High) cond = true; else if (p < High - Hyst) { cond = false; err = false; t = 0; }
        if (cond) { t += dt; if (t > delay) err = true; }
    }
};

int main(int argc, char**) {
    const bool useStatus = argc > 1;   // feed invalid-status samples (the generated component cannot see them)
    dao::bus::instance().reset();
    Probe c("brake");
    const double AP = 50, APH = 3, RP = 1.7, RPH = 0.2, HI = 90, HY = 3, DELAY = 1.0;
    auto w = [](const char* t, double v) { dao::bus::instance().write_parameter(std::string("/Turbine/BrakeVariant1/") + t, v); };
    w("BrakeFeedbackAppliedPressPx", AP); w("BrakeFeedbackAppliedPressHystPx", APH);
    w("BrakeFeedbackReleasedPressPx", RP); w("BrakeFeedbackReleasedPressHystPx", RPH);
    w("BrakePressureHighPx", HI); w("BrakePressureHighHystPx", HY); w("BrakePressureSupervisionTimePx", DELAY);
    RefActual ref; ref.AP = AP; ref.APH = APH; ref.RP = RP; ref.RPH = RPH; ref.enter();
    RefHigh hi{HI, HY, DELAY};
    const double dt = Comp::kCycleMs / 1000.0;

    // pressure profile: release -> build up -> apply -> hover around the limits -> drop -> release; some invalid samples
    std::vector<double> p;
    for (int i = 0; i < 20; ++i) p.push_back(0.5);
    for (int i = 0; i <= 100; ++i) p.push_back(i);               // ramp 0..100 bar
    for (int i = 0; i < 15; ++i) p.push_back(92);                // above High long enough to raise BrakePressureTooHigh
    for (int i = 0; i < 12; ++i) p.push_back(88);                // BETWEEN High-Hyst and High: monitor keeps the error (hysteresis)
    for (int i = 0; i < 10; ++i) p.push_back(70);                // below High-Hyst: error clears
    for (int i = 100; i >= 0; --i) p.push_back(i);               // ramp down
    int diffActual = 0, diffHigh = 0, firstDiff = -1;
    for (size_t i = 0; i < p.size(); ++i) {
        const bool valid = !(useStatus && i >= 130 && i < 134);   // 4 samples with invalid pressure status while applied
        c.press(p[i]);
        c.step();
        ref.scan(p[i], valid);
        hi.scan(p[i], dt);
        const bool same = (int)c.state() == ref.state && c.applied() == ref.fbApplied && c.released() == ref.fbReleased &&
                          c.led() == ref.led && c.motor() == ref.motor;
        if (!same) { ++diffActual; if (firstDiff < 0) firstDiff = (int)i; }
        if (c.tooHigh() != hi.err) ++diffHigh;
    }
    // inputs that were never published: the runtime constructor initialises them healthy (Ix_BrakeWearIndicatorOK(true) ...)
    dao::bus::instance().reset();
    Probe fresh("fresh");
    fresh.step();
    std::printf("samples=%zu actualStateDiffs=%d firstDiff=%d tooHighDiffs=%d wornBeforeFirstSample=%d\n", p.size(), diffActual, firstDiff, diffHigh, (int)fresh.worn());
    return 0;
}
'''


@unittest.skipUnless(shutil.which('c++'), 'no C++ compiler')
class BehaviorExperiment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        (cls.tmp / 'stubs.h').write_text(STUBS)
        (cls.tmp / 'main.cpp').write_text(MAIN)
        sources = sorted(str(p) for p in (ROOT / 'Turbine/BrakeVariant1/CBrakeVariant1').glob('C*.cpp'))
        cls.exe = cls.tmp / 'exp'
        build = subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Wpedantic', '-Werror', '-include', str(cls.tmp / 'stubs.h'), '-I', str(cls.tmp),
                                '-I', str(ROOT / 'runtime'), '-I', str(ROOT), str(cls.tmp / 'main.cpp'), *sources, '-o', str(cls.exe)],
                               capture_output=True, text=True)
        assert build.returncode == 0, build.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def run_exp(self, *args):
        out = subprocess.run([str(self.exe), *args], capture_output=True, text=True, check=True).stdout
        return dict(kv.split('=') for kv in out.split() if '=' in kv)

    def test_actual_state_machine_matches_the_runtime_when_all_samples_are_valid(self):
        r = self.run_exp()
        self.assertEqual(r['actualStateDiffs'], '0')

    def test_gap3_invalid_pressure_status_is_not_expressible(self):
        # the runtime drops to Undefined/InTransition on an invalid BrakePress status; the model cannot read a status
        r = self.run_exp('status')
        self.assertGreater(int(r['actualStateDiffs']), 0)

    def test_gap16_supervision_without_hysteresis_differs_from_the_condition_monitor(self):
        r = self.run_exp()
        self.assertGreater(int(r['tooHighDiffs']), 0)

    def test_gap19_inputs_have_no_initial_value_so_a_fresh_component_alarms(self):
        # runtime: Ix_BrakeWearIndicatorOK(true) -> no alarm until a real sample says otherwise; generated: bool{} == false -> BrakeWorn
        r = self.run_exp()
        self.assertEqual(r['wornBeforeFirstSample'], '1')


if __name__ == '__main__':
    unittest.main()
