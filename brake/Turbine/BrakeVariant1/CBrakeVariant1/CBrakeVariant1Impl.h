// Hand-written logic of CBrakeVariant1, merged into the GENERATED skeleton by subclassing it.
//
//   generated  Turbine/BrakeVariant1/CBrakeVariant1/CBrakeVariant1.{h,cpp}   ports, parameters, alarms, contract metadata, group publishing
//   manual     CBrakeVariant1Impl.{h,cpp}  (this, same folder)                         the logic of phBrakeVariant1/Source/BrakeVariant1/BrakeVariant1.cpp
//
// The generated class exposes one extension point, applicationStep(), which runs first in every cycle; the whole legacy Scan() goes there.
// Names of the private functions follow the runtime so a diff against BrakeVariant1.cpp stays readable.
#pragma once
#include <memory>
#include "Turbine/BrakeVariant1/CBrakeVariant1/CBrakeVariant1.h"
#include "Turbine/BrakeVariant1/CBrakeApplyAllowedRotorSpeed/CBrakeApplyAllowedRotorSpeedImpl.h"

namespace Turbine { namespace BrakeVariant1 {

class CBrakeVariant1Impl : public CBrakeVariant1::CBrakeVariant1 {
public:
    explicit CBrakeVariant1Impl(const halo::string& instanceName);

    // ---- command handlers (Cix_BrakeManualCtrl / ExternalCommand). The generator emits NO command code (Commands.kdl is commented out
    //      until Security.kdl roles exist), so the platform command layer must call these directly.
    void ManualApplyBrakeCmd();
    void ManualReleaseBrakeCmd();
    void ManualOpenSupplyValveCmd();
    void ManualCloseSupplyValveCmd();
    void ManualOpenApplyValve1Cmd();
    void ManualCloseApplyValve1Cmd();
    void ManualOpenApplyValve2Cmd();
    void ManualCloseApplyValve2Cmd();
    void ManualOpenDrainValveCmd();
    void ManualCloseDrainValveCmd();
    void StartAccTestValveControlCmd();
    void PerformAccTestValveControlCmd();
    void StartSupplyValveTestValveControlCmd();
    void StartApplyValve1TestValveControlCmd();
    void StartApplyValve2TestValveControlCmd();
    void StartDrainValveTestValveControlCmd();
    void PerformDrainValveTestValveControlCmd();
    void StartRebuildPressureValveControlCmd();

    const std::vector<legacy::LogEvent>& logs() const { return m_logs; }
    /// The component a sub-component call goes to (null while Px_BrakeApplyRotorSpeedLimitationEnabled is false).
    CBrakeApplyAllowedRotorSpeedImpl* rotorSpeed() { return m_rotor.get(); }

protected:
    void applicationStep() override;

    /// Status of the BrakePress input. The runtime reads `Ix_BrakePress.Status == status::Valid`; the generated port is a plain value without
    /// status, so this is the seam: the platform layer overrides it. Default: always valid (NOT what the runtime does when the signal fails).
    virtual bool brakePressValid() const { return true; }

private:
    using Req = BrakeRequest;
    using St = BrakeState;
    static constexpr double kDt = kCycleMs / 1000.0;

    // ---- accessors to the generated group ports (edit() = in-place access, published once at the end of the cycle)
    BrakeStatus& status() { return m_BrakeStatus.edit(); }
    BrakePermissions& permissions() { return m_BrakePermissions.edit(); }
    BrakeValves& valves() { return m_BrakeValves.edit(); }
    SafetySystemRequests& requests() { return m_SafetySystemRequests.edit(); }
    BrakeDiagnostics& diag() { return m_BrakeDiagnostics.edit(); }
    const SubOprCtrl::COprCmd& opr() const { return m_BrakeVariant1OperationCommand.get(); }

    void start();
    void tickTimers();
    void pollParameterChanges();

    // ---- parameter handlers
    void BrakeLeakageSlidingWindowTimeParameterUpdate();
    void ResetToggleCountFilters();
    void BrakeAccDrainingTimeParameterUpdate();

    // ---- helpers
    bool IsBrakeApplyAllowedBySafety() const;
    bool IsBrakeTempOk() const;
    bool IsRotorSpeedTooHigh() const;
    bool IsManualApplyRequested();
    bool IsManualReleaseRequested();
    bool IsBrakeApplyConditionOk();
    bool IsBrakeDrainConditionOk();
    bool IsAccPressLow() const;
    bool IsAccPressOk() const;
    bool IsAccPressTooLowToApply() const;
    bool IsFeedbackPreconditionValid() const;
    bool CountSupplyValveActivations() const;
    BrakeApplyNotAllowedReason ApplyNotAllowedReason() const;
    BrakeReleaseNotAllowedReason ReleaseNotAllowedReason() const;
    void SetBrakeValves(bool v1, bool v2, bool drain);
    void SetBrakeValvesRelease(bool isAutoState);
    void SetBrakeValvesApply(bool isAutoState);
    void SetBrakeValvesDrain();
    void SetBrakeApplySupervision(bool isReported);
    void setManualRequest(bool v1, bool v2, bool drain, bool supply, double fmin, double fmax, double pmin, double pmax);
    void takeOverCurrentValves();
    void LogBrakeApplied();
    void LogBrakeReleased();
    void returnState(bool supplyValve, SubOprCtrl::EState s);

    // ---- BrakeCtrl HSM
    void BrakeCtrlNormal_entry();
    void BrakeCtrlNormal_scan();
    void BrakeCtrlInactive_entry();
    void BrakeCtrlInactive_scan();
    void BrakeCtrlNormalRelease_entry();
    void BrakeCtrlNormalRelease_scan();
    void BrakeCtrlNormalApply_entry();
    void BrakeCtrlNormalApply_scan();
    void BrakeCtrlNormalDrainAccPress_entry();
    void BrakeCtrlNormalDrainAccPress_scan();
    void BrakeCtrlManual_entry();
    void BrakeCtrlManual_scan();
    void BrakeCtrlManual_exit();
    void BrakeCtrlManualValveCtrl_scan();
    void BrakeCtrlManualValveCtrl_exit();
    void BrakeCtrlManualRelease_entry();
    void BrakeCtrlManualRelease_scan();
    void BrakeCtrlManualRelease_exit();
    void BrakeCtrlManualApply_entry();
    void BrakeCtrlManualApply_scan();
    void BrakeCtrlManualApply_exit();
    // ---- BrakeSupplyValveCtrl HSM
    void BrakeSupplyValveCtrlNormal_scan();
    void BrakeSupplyValveCtrlNormalInactive_scan();
    void BrakeSupplyValveCtrlNormalClosed_entry();
    void BrakeSupplyValveCtrlNormalClosed_scan();
    void BrakeSupplyValveCtrlNormalClosed_exit();
    void BrakeSupplyValveCtrlNormalOpened_entry();
    void BrakeSupplyValveCtrlNormalOpened_scan();
    void BrakeSupplyValveCtrlManual_entry();
    void BrakeSupplyValveCtrlManual_scan();
    // ---- BrakeExpectedState / ActualState HSMs
    void BrakeExpectedStateCtrlReleased_entry();
    void BrakeExpectedStateCtrlReleased_scan();
    void BrakeExpectedStateCtrlReleased_exit();
    void BrakeExpectedStateCtrlApplied_entry();
    void BrakeExpectedStateCtrlApplied_scan();
    void BrakeActualStateUndefined_entry();
    void BrakeActualStateUndefined_scan();
    void BrakeActualStateReleased_entry();
    void BrakeActualStateReleased_scan();
    void BrakeActualStateApplied_entry();
    void BrakeActualStateApplied_scan();
    // ---- BrakeFeedback HSM
    void BrakeFeedbackIdle_entry();
    void BrakeFeedbackIdle_scan();
    void BrakeFeedbackSupervise_entry();
    void BrakeFeedbackSupervise_scan();
    void BrakeFeedbackSuperviseStabilize_entry();
    void BrakeFeedbackSuperviseStabilize_scan();
    void BrakeFeedbackSuperviseCount_entry();
    void BrakeFeedbackSuperviseCount_scan();
    void BrakeFeedbackSuperviseCountOk_entry();
    void BrakeFeedbackSuperviseCountOk_scan();
    void BrakeFeedbackSuperviseCountError_entry();
    void BrakeFeedbackSuperviseCountError_scan();
    void BrakeFeedbackSuperviseCountError_exit();
    // ---- MonitorLowAccPress HSM
    void MonitorLowAccPressInactive_entry();
    void MonitorLowAccPressInactive_scan();
    void MonitorLowAccPressSuperviseOk_entry();
    void MonitorLowAccPressSuperviseOk_scan();
    void MonitorLowAccPressSuperviseLow_entry();
    void MonitorLowAccPressSuperviseLow_scan();

    // ---- supervisions
    void SuperviseCircuitBreakers();
    void SuperviseThermistor();
    void SuperviseBrakeWearIndicator();
    void SuperviseHighAccumulatorPressure();
    void SuperviseHighBrakePressure();
    void SuperviseBrakeAppliedInProduction();
    void SuperviseBrakeApplyTimeout();
    void SuperviseBrakeLeakage();
    void SuperviseAccumulatorDrainingTooOften();
    void SuperviseBrakeValves();
    void DetermineBrakeAppliedTooLong();
    legacy::ECondition BrakePressureHighMonitor();
    legacy::ECondition BrakeAccDrainingDurationMonitor();

    // ---- state of the legacy component
    bool m_started = false;
    std::unique_ptr<CBrakeApplyAllowedRotorSpeedImpl> m_rotor;
    std::vector<legacy::LogEvent> m_logs;

    bool m_ManualApplyBrake = false, m_ManualReleaseBrake = false, m_ManualOpenSupplyValve = false, m_ManualOpenApplyValve1 = false,
         m_ManualOpenApplyValve2 = false, m_ManualOpenDrainValve = false, m_ManualValveCtrl = false, m_ManualWaitingForReconnect = false,
         m_BrakeFeedbackInconsistent = false, m_ManualBrakeSwitchValue = false;
    double m_ManualHydrFlowMax = 0, m_ManualHydrFlowMin = 0, m_ManualHydrPressMax = 0, m_ManualHydrPressMin = 0;
    St m_BrakeFeedbackCurrent = St::Released, m_BrakeMonitorState = St::Released;
    SubOprCtrl::EServiceModeType m_LastServiceMode = SubOprCtrl::eServiceModeNoService;

    legacy::Countdown Tx_BrakeSupplyValveActivationSlidingWindowTimer, Tx_BrakeFeedbackStabilizeTimer, Tx_BrakeSupplyValvePressStableTimer,
        Tx_BrakeAccDrainingActivationSlidingWindowTimer;
    legacy::Stopwatch Tx_LowAccPressStableTime, Tx_LowAccBrakeStateSettleTime, Tx_HighAccumulatorPressDelayTimer, Tx_BrakeReleaseTimer,
        Tx_BrakeFeedbackInconsistentTimer, Tx_BrakeApplyTime, Tx_BrakeManualModeReconnectTimer;
    legacy::RunningSum m_SupplyValveRunningMean, m_AccDrainingRunningMean, m_BrakeReleaseCountMean, m_BrakeApplyCountMean;
    legacy::ConditionMonitor m_BrakeAccDrainingDurationMonitor, m_BrakePressureHighMonitor;

    // parameter values seen by the change handlers (the runtime has callbacks, the stand-in does not)
    double m_seenLeakageWindow = -1, m_seenDrainWindow = -1, m_seenReleasedToggleTime = -1, m_seenAppliedToggleTime = -1;
    std::uint32_t m_seenAppliedToggleCount = ~0u;

    // ---- hierarchical state machines (declaration = the runtime constructor)
    legacy::HState Hx_BrakeCtrl, Hx_BrakeCtrlInactive, Hx_BrakeCtrlNormal, Hx_BrakeCtrlNormalRelease, Hx_BrakeCtrlNormalDrainAccPress,
        Hx_BrakeCtrlNormalApply, Hx_BrakeCtrlManual, Hx_BrakeCtrlManualValveCtrl, Hx_BrakeCtrlManualRelease, Hx_BrakeCtrlManualApply;
    legacy::HState Hx_BrakeExpectedStateCtrl, Hx_BrakeExpectedStateCtrlReleased, Hx_BrakeExpectedStateCtrlApplied;
    legacy::HState Hx_BrakeActualState, Hx_BrakeActualStateUndefined, Hx_BrakeActualStateReleased, Hx_BrakeActualStateApplied;
    legacy::HState Hx_BrakeSupplyValveCtrl, Hx_BrakeSupplyValveCtrlNormal, Hx_BrakeSupplyValveCtrlNormalInactive,
        Hx_BrakeSupplyValveCtrlNormalClosed, Hx_BrakeSupplyValveCtrlNormalOpened, Hx_BrakeSupplyValveCtrlManual;
    legacy::HState Hx_MonitorLowAccPress, Hx_MonitorLowAccPressInactive, Hx_MonitorLowAccPressSuperviseOk, Hx_MonitorLowAccPressSuperviseLow;
    legacy::HState Hx_BrakeFeedback, Hx_BrakeFeedbackIdle, Hx_BrakeFeedbackSupervise, Hx_BrakeFeedbackSuperviseStabilize,
        Hx_BrakeFeedbackSuperviseCount, Hx_BrakeFeedbackSuperviseCountOk, Hx_BrakeFeedbackSuperviseCountError;
    legacy::Hsm m_ctrl, m_supply, m_expected, m_actual, m_feedback, m_monitor;
};

}}  // namespace Turbine::BrakeVariant1
