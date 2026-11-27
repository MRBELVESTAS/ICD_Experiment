// Smoke test of the generated components: wiring by tag, state machine, supervisions, commands, metadata.
// Build and run with tests/run_cpp_tests.sh
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "Turbine/FireProtection/FireDetection/Variant1/CFireDetectionVariant1.h"
#include "Turbine/FireProtection/FireSuppression/Variant3/CFireSuppressionVariant3.h"

namespace FP = Turbine::FireProtection;
using Detection = FP::FireDetection::Variant1::CFireDetectionVariant1::CFireDetectionVariant1;
using Suppression = FP::FireSuppression::Variant3::CFireSuppressionVariant3::CFireSuppressionVariant3;

static int failures = 0;
#define CHECK(cond)                                                              \
    do {                                                                         \
        if (!(cond)) {                                                           \
            std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #cond);          \
            ++failures;                                                          \
        }                                                                        \
    } while (0)

// Hand-written application logic lives in subclasses that override applicationStep()
// and drive the generated ports.
struct TestDetection : Detection {
    using Detection::Detection;
    void setSmoke(bool v) { m_FD_NacelleSmokeDetected.set(v); }
    void setHeat(bool v) { m_FD_NacelleHeatAlarm.set(v); }
    void setHealth(FP::DetectorHealth h) { m_FD_DetectorHealth.set(h); }
};

struct TestSuppression : Suppression {
    using Suppression::Suppression;
    void setPressure(double bar) { m_FS3_AgentPressure.set(bar); }
    bool discharging() const { return m_FS_DischargeActive.get(); }
    FP::SuppressionState published() const { return m_FS_SuppressionState.get(); }
};

static void runCycles(TestDetection& d, TestSuppression& s, int cycles)
{
    for (int i = 0; i < cycles; ++i) {
        d.step();
        s.step();
    }
}

static void run(TestDetection& d, TestSuppression& s, int seconds)
{
    runCycles(d, s, seconds * 1000 / int(Suppression::kCycleMs));
}

int main()
{
    dao::bus::instance().reset();
    TestDetection det("det");
    TestSuppression sup("sup");
    const dao::session fireOfficer{"FireOfficer"};
    const dao::session technician{"ServiceTechnician"};
    const dao::session nobody{};

    // Metadata mirrors the model
    CHECK(Suppression::kSignalCount == 11 && Suppression::kParameterCount == 6);
    CHECK(std::strcmp(Suppression::kParameters[0].tag, "/Turbine/FireProtection/FireSuppression/Variant3/FS3_PreDischargeDelayPx") == 0);
    CHECK(Suppression::kParameters[0].hasRange && Suppression::kParameters[0].max == 60.0);
    CHECK(dao::bus::instance().has_command("FS3_ManualDischarge"));

    sup.setPressure(200.0);
    det.setHealth(FP::DetectorHealth::Ok);
    run(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Idle);
    CHECK(sup.published() == FP::SuppressionState::Idle);

    // One detector is not enough in DualDetector mode (the default)
    det.setSmoke(true);
    run(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Armed);
    // Both detectors confirm: PreDischarge, then Discharging after FS3_PreDischargeDelay (30 s)
    det.setHeat(true);
    run(det, sup, 1);
    CHECK(sup.state() == Suppression::State::PreDischarge);
    run(det, sup, 29);
    CHECK(sup.state() == Suppression::State::PreDischarge && !sup.discharging());
    run(det, sup, 2);
    CHECK(sup.state() == Suppression::State::Discharging && sup.discharging());
    // Discharge for FS3_DischargeDuration (60 s) then Discharged, which raises the alarm
    run(det, sup, 61);
    CHECK(sup.state() == Suppression::State::Discharged && !sup.discharging());
    CHECK(dao::bus::instance().alarm_active("SuppressionDischarged"));

    // Reset needs a role; pressure is fine and the fire is out, so Idle is reached
    det.setSmoke(false);
    det.setHeat(false);
    CHECK(sup.FS3_ResetFault(nobody) == Suppression::CommandResult::RejectedNotAuthorized);
    run(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Discharged);
    CHECK(sup.FS3_ResetFault(fireOfficer) == Suppression::CommandResult::Accepted);
    runCycles(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Idle);

    // Parameters are written by tag; SingleDetector confirms with smoke alone
    run(det, sup, 1);
    CHECK(dao::bus::instance().write_parameter("/Turbine/FireProtection/FireSuppression/Variant3/FS3_ConfirmationModePx",
                                               FP::ConfirmationMode::SingleDetector));
    det.setSmoke(true);
    run(det, sup, 2);
    CHECK(sup.state() == Suppression::State::PreDischarge);
    det.setSmoke(false);  // false alarm: PreDischarge -> Armed -> Idle, one cycle each
    runCycles(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Armed);
    runCycles(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Idle);

    // Inhibit and release
    CHECK(sup.FS3_InhibitDischarge(fireOfficer) == Suppression::CommandResult::RejectedNotAuthorized);
    CHECK(sup.FS3_InhibitDischarge(technician) == Suppression::CommandResult::Accepted);
    run(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Inhibited);
    CHECK(sup.FS3_ReleaseInhibit(technician) == Suppression::CommandResult::Accepted);
    run(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Idle);

    // Low agent pressure for longer than FS3_SignalInvalidDelay (5 s) latches a fault and blocks discharge
    sup.setPressure(100.0);
    run(det, sup, 4);
    CHECK(!dao::bus::instance().alarm_active("AgentPressureLowFault"));
    run(det, sup, 2);
    CHECK(dao::bus::instance().alarm_active("AgentPressureLowFault"));
    run(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Fault);
    CHECK(sup.FS3_ManualDischarge(fireOfficer, FP::FireZone::Nacelle) == Suppression::CommandResult::Accepted);
    run(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Fault);  // precondition not met, request is dropped
    sup.setPressure(200.0);
    run(det, sup, 1);
    CHECK(!dao::bus::instance().alarm_active("AgentPressureLowFault"));
    CHECK(sup.FS3_ResetFault(technician) == Suppression::CommandResult::Accepted);
    run(det, sup, 1);
    CHECK(sup.state() == Suppression::State::Idle);

    // Detection alarms come from supervisions
    det.setHealth(FP::DetectorHealth::Failed);
    run(det, sup, 59);
    CHECK(!dao::bus::instance().alarm_active("SmokeDetectorFault"));
    run(det, sup, 3);
    CHECK(dao::bus::instance().alarm_active("SmokeDetectorFault"));

    std::printf(failures ? "%d check(s) FAILED\n" : "all checks passed\n", failures);
    return failures ? 1 : 0;
}
