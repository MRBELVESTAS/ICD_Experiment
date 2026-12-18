// Scenario tests of the hand-written CBrakeVariant1Impl running on the GENERATED skeleton (stand-in runtime, 100 ms cycle).
// Each scenario builds a fresh component, sets parameters through the parameter tags, publishes inputs on the bus and steps cycles.
#include <cstdio>
#include <string>
#include "Turbine/BrakeSystem/BrakeVariant1/src/CBrakeVariant1Impl.h"

namespace S = Turbine::BrakeSystem;
namespace B = Turbine::BrakeSystem::BrakeVariant1;
static int g_fail = 0, g_checks = 0;
#define CHECK(c) do { ++g_checks; if (!(c)) { ++g_fail; std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #c); } } while (0)

struct Probe : B::CBrakeVariant1Impl {
    using CBrakeVariant1Impl::CBrakeVariant1Impl;
    bool brakePressValidFlag = true;
    bool brakePressValid() const override { return brakePressValidFlag; }
    const S::BrakeStatus& st() { return m_BrakeStatus.get(); }
    const S::BrakePermissions& perm() { return m_BrakePermissions.get(); }
    const B::BrakeDirectValves& valves() { return m_BrakeDirectValves.get(); }
    bool supplyValveOpen() { return m_BrakeSupplyValveOpen.get(); }
    const B::SafetySystemRequests& req() { return m_SafetySystemRequests.get(); }
    const B::BrakeDiagnostics& diag() { return m_BrakeDiagnostics.get(); }
    bool alarm(const char* n) {
        return dao::bus::instance().alarm_active(n);
    }
    bool led() { return m_ModeSelectorLEDFlashingRequest.get(); }
    bool motor() { return m_MotorModeAllowed.get(); }
    bool hydrSupply() { return m_HydrSupplyRequest.get(); }
    double hydrFlowMin() { return m_HydrFlowMinRequest.get(); }
    EAcousticSignallingRequest acousticApplyError() { return m_BrakeApplyErrorAcousticSignallingRequest.get(); }
    EAcousticSignallingRequest acousticHot() { return m_BrakeHotAcousticSignallingRequest.get(); }
    SubOprCtrl::EState ctrlReturn() { return m_BrakeCtrlReturnState.get().state; }
};

template <class T> static void in(const char* tag, T v) { dao::bus::instance().publish(tag, &v); }
static void par(const char* name, double v) { dao::bus::instance().write_parameter(std::string("/Turbine/BrakeVariant1/") + name + "Px", v); }
static void parb(const char* name, bool v) { dao::bus::instance().write_parameter(std::string("/Turbine/BrakeVariant1/") + name + "Px", v); }
static void pars(const char* name, const std::string& v) { dao::bus::instance().write_parameter(std::string("/Turbine/BrakeVariant1/") + name + "Px", v); }
static void run(Probe& b, int cycles) { for (int i = 0; i < cycles; ++i) { legacy::Clock::advance(B::CBrakeVariant1::kCycleMs / 1000.0); b.step(); } }  // the scheduler's job

// parameters of a plausible turbine type (values in the range of the PMX relation TurbineType; flags set per scenario)
static void typicalParameters() {
    par("BrakeFeedbackAppliedPress", 50); par("BrakeFeedbackAppliedPressHyst", 3); par("BrakeFeedbackReleasedPress", 1.7); par("BrakeFeedbackReleasedPressHyst", 0.2);
    par("BrakeSupplyValvePressAppliedLimit", 100); par("BrakeSupplyValvePressReleasedLimit", 80); par("BrakeSupplyValvePressHyst", 1);
    par("AccumulatorPressureLimitBrakeApplied", 70); par("AccumulatorPressureLimitBrakeReleased", 60); par("BrakeReleasePressureMinLimit", 30);
    par("BrakeAccumulatorPressureMaxLimit", 120); par("BrakeAccumulatorPressureMaxLimitHyst", 2); par("ThermalConditionStabilizeTime", 1.0);
    par("ThermistorPressureLimit", 3); par("BrakePressureHigh", 90); par("BrakeApplyMaxTime", 1000);
    pars("BrakeApplyErrorSupervisionType", "WarningMode");
}
static void healthyInputs() {
    in<bool>("BrakeThermistorOK", true); in<bool>("BrakeWearIndicatorOK", true); in<bool>("BrakeThermistor1Ok", true); in<bool>("BrakeThermistor2Ok", true);
    in<bool>("BrakeWearIndicator1Ok", true); in<bool>("BrakeWearIndicator2Ok", true); in<bool>("BrakeApplyValve1CBOk", true);
    in<bool>("BrakeApplyValve2CBOk", true); in<bool>("BrakeDrainValveCBOk", true);
    in<bool>("SafetySystemBrakeApplyAllowed", true); in<bool>("SafetySystemBrakeReleaseAllowed", true);
}
static SubOprCtrl::COprCmd cmd(SubOprCtrl::ECmd c, bool manInTurbine = false, SubOprCtrl::EServiceModeType s = SubOprCtrl::eServiceModeNoService) {
    SubOprCtrl::COprCmd o; o.cmd = c; o.manInTurbine = manInTurbine; o.service = s; return o;
}

static void actualStateAndLogs() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    in("BrakePress", 0.5); in("BrakeAccumulatorPress", 100.0); run(b, 3);
    CHECK(b.st().BrakeState == S::BrakeState::Released && b.st().BrakeFeedbackReleased && !b.st().BrakeFeedbackApplied);
    CHECK(!b.led() && b.motor());
    in("BrakePress", 20.0); run(b, 1);
    CHECK(b.st().BrakeState == S::BrakeState::InTransition && b.led() && !b.motor());
    in("BrakePress", 60.0); run(b, 2);
    CHECK(b.st().BrakeState == S::BrakeState::Applied && b.st().BrakeFeedbackApplied);
    bool applied = false, released = false;
    for (auto& l : b.logs()) { applied |= l.tag == "Lx_BrakeApplied"; released |= l.tag == "Lx_BrakeReleased"; }
    CHECK(applied && released);
    b.brakePressValidFlag = false; run(b, 1);  // the seam: with a status the machine falls back to InTransition
    CHECK(b.st().BrakeState == S::BrakeState::InTransition);
}

static void autoApplyAndRelease() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    in("BrakePress", 0.5); in("BrakeAccumulatorPress", 100.0); in("BrakeVariant1OperationCommand", cmd(SubOprCtrl::AutoCmd, true));
    run(b, 3);
    CHECK(b.perm().BrakeApplyAllowed && b.st().BrakeOperationRequest == S::BrakeRequest::Release);
    CHECK(!b.valves().BrakeApplyValve1Open && b.valves().BrakeDrainValveOpen && b.ctrlReturn() == SubOprCtrl::Auto);
    in<bool>("BrakeManualSwitchApplied", true); run(b, 2);
    CHECK(b.st().BrakeOperationRequest == S::BrakeRequest::Apply);
    CHECK(b.valves().BrakeApplyValve1Open && b.valves().BrakeApplyValve2Open && !b.valves().BrakeDrainValveOpen && b.diag().TurbineControlBrakeApplied);
    run(b, 2);
    CHECK(b.st().BrakeExpectedState == S::BrakeState::Applied);
    in<bool>("BrakeManualSwitchApplied", false); run(b, 2);
    CHECK(b.st().BrakeOperationRequest == S::BrakeRequest::Release && !b.valves().BrakeApplyValve1Open && b.valves().BrakeDrainValveOpen);
    run(b, 2);
    CHECK(b.st().BrakeExpectedState == S::BrakeState::Released);
}

static void protocolInterface() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    parb("SafetyProtocolInterface", true); parb("BrakeApplyProtocolInterfaceUpdated", true);
    in("BrakePress", 0.5); in("BrakeAccumulatorPress", 100.0); in("BrakeVariant1OperationCommand", cmd(SubOprCtrl::AutoCmd, true));
    in<bool>("BrakeManualSwitchApplied", true); run(b, 5);
    CHECK(b.req().SafetySystemBrakeApplyRequest && !b.req().SafetySystemBrakeManualControlRequest);
    CHECK(!b.valves().BrakeApplyValve1Open);  // valves are NOT driven directly any more (but the generated group still publishes them)
    in<bool>("BrakeManualSwitchApplied", false); run(b, 3);
    CHECK(!b.req().SafetySystemBrakeApplyRequest);
}

static void accumulatorDraining() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    in("BrakePress", 0.5); in("BrakeVariant1OperationCommand", cmd(SubOprCtrl::AutoCmd, true));
    in("BrakeAccumulatorPress", 130.0); run(b, 12);  // above max limit longer than ThermalConditionStabilizeTime (1 s)
    CHECK(b.diag().BrakeAccumulatorPressTooHigh && b.alarm("BrakeAccumulatorPressTooHigh"));
    CHECK(b.st().BrakeOperationRequest == S::BrakeRequest::Drain && b.diag().AccDrainingActive);
    CHECK(b.valves().BrakeApplyValve1Open && !b.valves().BrakeApplyValve2Open && b.valves().BrakeDrainValveOpen);
    CHECK(b.diag().BrakeAccDrainingCounter >= 1);
    CHECK(b.st().BrakeExpectedState == S::BrakeState::Applied);  // draining counts as "applied" for the expected state
    in("BrakeAccumulatorPress", 100.0); run(b, 3);
    CHECK(!b.diag().BrakeAccumulatorPressTooHigh && !b.diag().AccDrainingActive && b.st().BrakeOperationRequest == S::BrakeRequest::Release);
}

static void supplyValve() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    par("BrakeAccumulatorFlowRequest", 20); par("BrakeSupplyValvePressStableTime", 1.0);
    par("BrakeLeakageBrakeReleaseStableTime", 0.5);  // activations only count once the brake has been released this long (default 60 s)
    in("BrakePress", 0.5); in("BrakeAccumulatorPress", 90.0); run(b, 5);
    CHECK(!b.supplyValveOpen());  // pressure above the released limit: timer keeps restarting
    in("BrakeAccumulatorPress", 50.0); run(b, 5);
    CHECK(!b.supplyValveOpen());  // not stable long enough yet
    run(b, 8);
    CHECK(b.supplyValveOpen() && b.hydrSupply() && b.hydrFlowMin() == 20.0);
    CHECK(b.diag().ActivationCounter >= 1);
    in("BrakeAccumulatorPress", 90.0); run(b, 2);
    CHECK(!b.supplyValveOpen() && !b.hydrSupply());
}

static void alarmsAndPermissions() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    parb("BrakeValvesCBFeedbackInstalled", true); parb("BrakeValveSupervisionEnabled", true);
    in("BrakePress", 0.5); in("BrakeAccumulatorPress", 100.0); run(b, 3);
    CHECK(!b.alarm("BrakeWorn") && !b.alarm("BrakeHotLowBrakePressure") && b.perm().BrakeApplyAllowed);
    in<bool>("BrakeWearIndicatorOK", false); in<bool>("BrakeThermistorOK", false); in<bool>("BrakeApplyValve1CBOk", false);
    in<bool>("BrakeApplyValve2CBOk", false); in<bool>("BrakeDrainValveFaulty", true); run(b, 2);
    CHECK(b.alarm("BrakeWorn") && b.alarm("BrakeHotLowBrakePressure") && !b.alarm("BrakeHotHighBrakePressure"));
    CHECK(b.alarm("BrakeApplyValve1CBActivated") && b.alarm("BrakeApplyValve2CBActivated") && !b.alarm("BrakeDrainValveCBActivated"));
    CHECK(b.alarm("BrakeDrainValveFaulty") && b.acousticHot() == eCautionSignalReq);
    CHECK(!b.perm().BrakeApplyAllowed && b.perm().BrakeApplyNotAllowedReason == S::BrakeApplyNotAllowedReason::TemperatureTooHigh);
    in<bool>("BrakeThermistorOK", true); run(b, 2);
    CHECK(!b.alarm("BrakeHotLowBrakePressure") && b.perm().BrakeApplyAllowed);
    // BrakePressureTooHigh: condition monitor with delay and hysteresis
    in("BrakePress", 95.0); run(b, 5); CHECK(!b.alarm("BrakePressureTooHigh"));
    run(b, 10); CHECK(b.alarm("BrakePressureTooHigh"));
    in("BrakePress", 88.0); run(b, 3); CHECK(b.alarm("BrakePressureTooHigh"));  // between High-Hyst and High: unchanged
    in("BrakePress", 80.0); run(b, 2); CHECK(!b.alarm("BrakePressureTooHigh"));
    // signal-fault alarms need input status: not ported
    CHECK(!b.alarm("BrakeSignalFault") && !b.alarm("BrakePressSignalFault"));
}

static void safetyReasons() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    parb("BrakeApplyAllowedInterfaceUpdated", true); parb("BrakeReleaseAllowedInterfaceUpdated", true);
    in<bool>("SafetySystemBrakeApplyAllowed", false); in<std::uint32_t>("SafetySystemBrakeApplyFailReason", 0b00100);
    in<bool>("SafetySystemBrakeReleaseAllowed", false); in<std::uint32_t>("SafetySystemBrakeReleaseFailReason", 0b01000); run(b, 2);
    CHECK(!b.perm().BrakeApplyAllowed && b.perm().BrakeApplyNotAllowedReason == S::BrakeApplyNotAllowedReason::PitchAngleTooLow);
    CHECK(!b.perm().BrakeReleaseAllowed && b.perm().BrakeReleaseNotAllowedReason == S::BrakeReleaseNotAllowedReason::RotorLockInTransit);
    in<std::uint32_t>("SafetySystemBrakeApplyFailReason", 0); in<std::uint32_t>("SafetySystemBrakeReleaseFailReason", 0); run(b, 1);
    CHECK(b.perm().BrakeApplyNotAllowedReason == S::BrakeApplyNotAllowedReason::BlockedBySafety);
    CHECK(b.perm().BrakeReleaseNotAllowedReason == S::BrakeReleaseNotAllowedReason::BlockedBySafety);
}

static void feedbackSupervision() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    par("BrakeApplyPressStableTime", 1.0); par("BrakeFeedbackErrorStableTime", 1.0);
    in("BrakeAccumulatorPress", 100.0); in("BrakePress", 0.5); run(b, 3);
    in<bool>("SafetySystemBrakeApplied", true);  // the safety system applies the brake -> expected Applied; pressure stays low
    run(b, 40);
    CHECK(b.st().BrakeExpectedState == S::BrakeState::Applied);
    CHECK(b.alarm("BrakeApplyError") && !b.alarm("BrakeApplyError1") && b.acousticApplyError() == eCautionSignalReq);
    in("BrakePress", 60.0); run(b, 8);  // the brake finally applies: the error clears
    CHECK(!b.alarm("BrakeApplyError") && b.acousticApplyError() == eDeactivateSignalReq);
}

static void rotorSpeedSubComponent() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    parb("BrakeApplyRotorSpeedLimitationEnabled", true); par("GearRatio", 100); par("BrakeApplyRotorSpeedMax", 0.5); par("RotorSpeedMeanTime", 1.0);
    in("BrakePress", 0.5); in("BrakeAccumulatorPress", 100.0); in("GeneratorTachoSpeed", 20.0); run(b, 15);  // 0.2 rpm
    CHECK(b.rotorSpeed() != nullptr && !b.rotorSpeed()->RotorSpeedTooHigh() && b.perm().BrakeApplyAllowed);
    in("GeneratorTachoSpeed", 80.0); run(b, 15);  // 0.8 rpm > 0.5
    CHECK(b.rotorSpeed()->RotorSpeedTooHigh() && !b.perm().BrakeApplyAllowed);
    CHECK(b.perm().BrakeApplyNotAllowedReason == S::BrakeApplyNotAllowedReason::RotorSpeedTooHigh);
}

static void manualModeAndCommands() {
    dao::bus::instance().reset(); Probe b("brake"); typicalParameters(); healthyInputs();
    in("BrakePress", 0.5); in("BrakeAccumulatorPress", 100.0);
    in("BrakeVariant1OperationCommand", cmd(SubOprCtrl::ManCmd, true, SubOprCtrl::eServiceModeService)); run(b, 3);
    CHECK(b.ctrlReturn() == SubOprCtrl::Manual);
    b.ManualApplyBrakeCmd(); run(b, 4);
    CHECK(b.st().BrakeOperationRequest == S::BrakeRequest::ManualApply && b.valves().BrakeApplyValve1Open);
    b.StartAccTestValveControlCmd(); run(b, 4);  // test-function command: manual valve control, supply valve open, apply/drain closed
    // the runtime NEVER publishes BrakeRequest::ManualValveCtrl (dead enumerator, no entry action in ValveCtrl): the previous request stays
    CHECK(b.st().BrakeOperationRequest == S::BrakeRequest::ManualApply && b.supplyValveOpen() && b.hydrSupply());
    CHECK(!b.valves().BrakeApplyValve1Open && !b.valves().BrakeDrainValveOpen);
    in("BrakeVariant1OperationCommand", cmd(SubOprCtrl::AutoCmd, true)); run(b, 40);  // leaving manual: back to normal after the reconnect time
    CHECK(b.ctrlReturn() == SubOprCtrl::Auto && b.st().BrakeOperationRequest == S::BrakeRequest::Release);
}

static void freshComponentIsQuiet() {
    dao::bus::instance().reset(); Probe b("brake");
    run(b, 2);  // no input published at all: the runtime constructor initialises the inputs healthy
    CHECK(!b.alarm("BrakeWorn") && !b.alarm("BrakeHotLowBrakePressure") && !b.alarm("BrakeHotHighBrakePressure"));
    CHECK(!b.alarm("BrakeApplyValve1CBActivated") && !b.alarm("BrakeApplyValve1Faulty"));
    CHECK(b.perm().BrakeApplyAllowed && b.perm().BrakeReleaseAllowed);
}

int main() {
    freshComponentIsQuiet(); actualStateAndLogs(); autoApplyAndRelease(); protocolInterface(); accumulatorDraining(); supplyValve();
    alarmsAndPermissions(); safetyReasons(); feedbackSupervision(); rotorSpeedSubComponent(); manualModeAndCommands();
    std::printf("%d checks, %d failed\n", g_checks, g_fail);
    return g_fail ? 1 : 0;
}
