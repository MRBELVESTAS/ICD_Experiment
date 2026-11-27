#include "CBrakeVariant1Impl.h"

namespace Turbine { namespace BrakeVariant1 {

#define H(fn) [this] { fn(); }

CBrakeVariant1Impl::CBrakeVariant1Impl(const halo::string& instanceName)
    : CBrakeVariant1::CBrakeVariant1(instanceName),
      m_BrakeAccDrainingDurationMonitor([this] { return m_BrakeAccDrainingMaxTime.get(); }, [this] { return BrakeAccDrainingDurationMonitor(); }),
      m_BrakePressureHighMonitor([this] { return m_BrakePressureSupervisionTime.get(); }, [this] { return BrakePressureHighMonitor(); }),
      Hx_BrakeCtrl("BrakeCtrl"),
      Hx_BrakeCtrlInactive("BrakeCtrlInactive", H(BrakeCtrlInactive_entry), H(BrakeCtrlInactive_scan)),
      Hx_BrakeCtrlNormal("BrakeCtrlNormal", H(BrakeCtrlNormal_entry), H(BrakeCtrlNormal_scan)),
      Hx_BrakeCtrlNormalRelease("Release", H(BrakeCtrlNormalRelease_entry), H(BrakeCtrlNormalRelease_scan)),
      Hx_BrakeCtrlNormalDrainAccPress("DrainAccPress", H(BrakeCtrlNormalDrainAccPress_entry), H(BrakeCtrlNormalDrainAccPress_scan)),
      Hx_BrakeCtrlNormalApply("Apply", H(BrakeCtrlNormalApply_entry), H(BrakeCtrlNormalApply_scan)),
      Hx_BrakeCtrlManual("BrakeCtrlManual", H(BrakeCtrlManual_entry), H(BrakeCtrlManual_scan), H(BrakeCtrlManual_exit)),
      Hx_BrakeCtrlManualValveCtrl("ValveCtrl", {}, H(BrakeCtrlManualValveCtrl_scan), H(BrakeCtrlManualValveCtrl_exit)),
      Hx_BrakeCtrlManualRelease("Release", H(BrakeCtrlManualRelease_entry), H(BrakeCtrlManualRelease_scan), H(BrakeCtrlManualRelease_exit)),
      Hx_BrakeCtrlManualApply("Apply", H(BrakeCtrlManualApply_entry), H(BrakeCtrlManualApply_scan), H(BrakeCtrlManualApply_exit)),
      Hx_BrakeExpectedStateCtrl("ExpectedBrakeState"),
      Hx_BrakeExpectedStateCtrlReleased("Released", H(BrakeExpectedStateCtrlReleased_entry), H(BrakeExpectedStateCtrlReleased_scan),
                                        H(BrakeExpectedStateCtrlReleased_exit)),
      Hx_BrakeExpectedStateCtrlApplied("Applied", H(BrakeExpectedStateCtrlApplied_entry), H(BrakeExpectedStateCtrlApplied_scan)),
      Hx_BrakeActualState("BrakeActualState"),
      Hx_BrakeActualStateUndefined("BrakeActualStateUndefined", H(BrakeActualStateUndefined_entry), H(BrakeActualStateUndefined_scan)),
      Hx_BrakeActualStateReleased("BrakeActualStateReleased", H(BrakeActualStateReleased_entry), H(BrakeActualStateReleased_scan)),
      Hx_BrakeActualStateApplied("BrakeActualStateApplied", H(BrakeActualStateApplied_entry), H(BrakeActualStateApplied_scan)),
      Hx_BrakeSupplyValveCtrl("BrakeSupplyValveCtrl"),
      Hx_BrakeSupplyValveCtrlNormal("BrakeSupplyValveCtrlNormal", {}, H(BrakeSupplyValveCtrlNormal_scan)),
      Hx_BrakeSupplyValveCtrlNormalInactive("Inactive", {}, H(BrakeSupplyValveCtrlNormalInactive_scan)),
      Hx_BrakeSupplyValveCtrlNormalClosed("Closed", H(BrakeSupplyValveCtrlNormalClosed_entry), H(BrakeSupplyValveCtrlNormalClosed_scan),
                                          H(BrakeSupplyValveCtrlNormalClosed_exit)),
      Hx_BrakeSupplyValveCtrlNormalOpened("Opened", H(BrakeSupplyValveCtrlNormalOpened_entry), H(BrakeSupplyValveCtrlNormalOpened_scan)),
      Hx_BrakeSupplyValveCtrlManual("BrakeSupplyValveCtrlManual", H(BrakeSupplyValveCtrlManual_entry), H(BrakeSupplyValveCtrlManual_scan)),
      Hx_MonitorLowAccPress("MonitorLowAccPress"),
      Hx_MonitorLowAccPressInactive("MonitorLowAccPressInactive", H(MonitorLowAccPressInactive_entry), H(MonitorLowAccPressInactive_scan)),
      Hx_MonitorLowAccPressSuperviseOk("MonitorLowAccPressOk", H(MonitorLowAccPressSuperviseOk_entry), H(MonitorLowAccPressSuperviseOk_scan)),
      Hx_MonitorLowAccPressSuperviseLow("MonitorLowAccPressLow", H(MonitorLowAccPressSuperviseLow_entry), H(MonitorLowAccPressSuperviseLow_scan)),
      Hx_BrakeFeedback("BrakeFeedback"),
      Hx_BrakeFeedbackIdle("BrakeFeedbackIdle", H(BrakeFeedbackIdle_entry), H(BrakeFeedbackIdle_scan)),
      Hx_BrakeFeedbackSupervise("BrakeFeedbackSupervise", H(BrakeFeedbackSupervise_entry), H(BrakeFeedbackSupervise_scan)),
      Hx_BrakeFeedbackSuperviseStabilize("Stabilize", H(BrakeFeedbackSuperviseStabilize_entry), H(BrakeFeedbackSuperviseStabilize_scan)),
      Hx_BrakeFeedbackSuperviseCount("Count", H(BrakeFeedbackSuperviseCount_entry), H(BrakeFeedbackSuperviseCount_scan)),
      Hx_BrakeFeedbackSuperviseCountOk("OK", H(BrakeFeedbackSuperviseCountOk_entry), H(BrakeFeedbackSuperviseCountOk_scan)),
      Hx_BrakeFeedbackSuperviseCountError("Error", H(BrakeFeedbackSuperviseCountError_entry), H(BrakeFeedbackSuperviseCountError_scan),
                                          H(BrakeFeedbackSuperviseCountError_exit)),
      m_ctrl(Hx_BrakeCtrl), m_supply(Hx_BrakeSupplyValveCtrl), m_expected(Hx_BrakeExpectedStateCtrl), m_actual(Hx_BrakeActualState),
      m_feedback(Hx_BrakeFeedback), m_monitor(Hx_MonitorLowAccPress) {
    // attach BrakeCtrl HSM
    Hx_BrakeCtrl.initial = &Hx_BrakeCtrlNormal;
    Hx_BrakeCtrl.substate(Hx_BrakeCtrlManual);
    Hx_BrakeCtrl.substate(Hx_BrakeCtrlInactive);
    Hx_BrakeCtrl.substate(Hx_BrakeCtrlNormal);
    Hx_BrakeCtrlNormal.initial = &Hx_BrakeCtrlNormalRelease;
    Hx_BrakeCtrlNormal.substate(Hx_BrakeCtrlNormalApply);
    Hx_BrakeCtrlNormal.substate(Hx_BrakeCtrlNormalDrainAccPress);
    Hx_BrakeCtrlNormal.substate(Hx_BrakeCtrlNormalRelease);
    Hx_BrakeCtrlManual.initial = &Hx_BrakeCtrlManualRelease;
    Hx_BrakeCtrlManual.substate(Hx_BrakeCtrlManualValveCtrl);
    Hx_BrakeCtrlManual.substate(Hx_BrakeCtrlManualApply);
    Hx_BrakeCtrlManual.substate(Hx_BrakeCtrlManualRelease);
    // BrakeSupplyValveCtrl HSM
    Hx_BrakeSupplyValveCtrl.initial = &Hx_BrakeSupplyValveCtrlNormal;
    Hx_BrakeSupplyValveCtrl.substate(Hx_BrakeSupplyValveCtrlNormal);
    Hx_BrakeSupplyValveCtrl.substate(Hx_BrakeSupplyValveCtrlManual);
    Hx_BrakeSupplyValveCtrlNormal.initial = &Hx_BrakeSupplyValveCtrlNormalClosed;
    Hx_BrakeSupplyValveCtrlNormal.substate(Hx_BrakeSupplyValveCtrlNormalClosed);
    Hx_BrakeSupplyValveCtrlNormal.substate(Hx_BrakeSupplyValveCtrlNormalOpened);
    Hx_BrakeSupplyValveCtrlNormal.substate(Hx_BrakeSupplyValveCtrlNormalInactive);
    // BrakeExpectedStateCtrl / BrakeActualState HSMs
    Hx_BrakeExpectedStateCtrl.initial = &Hx_BrakeExpectedStateCtrlReleased;
    Hx_BrakeExpectedStateCtrl.substate(Hx_BrakeExpectedStateCtrlReleased);
    Hx_BrakeExpectedStateCtrl.substate(Hx_BrakeExpectedStateCtrlApplied);
    Hx_BrakeActualState.initial = &Hx_BrakeActualStateUndefined;
    Hx_BrakeActualState.substate(Hx_BrakeActualStateUndefined);
    Hx_BrakeActualState.substate(Hx_BrakeActualStateApplied);
    Hx_BrakeActualState.substate(Hx_BrakeActualStateReleased);
    // BrakeFeedback HSM
    Hx_BrakeFeedback.initial = &Hx_BrakeFeedbackSupervise;
    Hx_BrakeFeedback.substate(Hx_BrakeFeedbackIdle);
    Hx_BrakeFeedback.substate(Hx_BrakeFeedbackSupervise);
    Hx_BrakeFeedbackSupervise.initial = &Hx_BrakeFeedbackSuperviseStabilize;
    Hx_BrakeFeedbackSupervise.substate(Hx_BrakeFeedbackSuperviseStabilize);
    Hx_BrakeFeedbackSupervise.substate(Hx_BrakeFeedbackSuperviseCount);
    Hx_BrakeFeedbackSuperviseCount.initial = &Hx_BrakeFeedbackSuperviseCountOk;
    Hx_BrakeFeedbackSuperviseCount.substate(Hx_BrakeFeedbackSuperviseCountOk);
    Hx_BrakeFeedbackSuperviseCount.substate(Hx_BrakeFeedbackSuperviseCountError);
    // MonitorLowAccPress HSM
    Hx_MonitorLowAccPress.initial = &Hx_MonitorLowAccPressInactive;
    Hx_MonitorLowAccPress.substate(Hx_MonitorLowAccPressSuperviseOk);
    Hx_MonitorLowAccPress.substate(Hx_MonitorLowAccPressSuperviseLow);
    Hx_MonitorLowAccPress.substate(Hx_MonitorLowAccPressInactive);

    // Constructor defaults of the runtime that the generated port declarations cannot express (the model has no initial value for inputs):
    // inputs start healthy in the runtime (Ix_BrakeWearIndicatorOK(true) ...), but a generated dao::input starts at false and would raise BrakeWorn,
    // BrakeHot* and the CB alarms in the first cycle. HACK: deliver the initial values over the name-based bus; there is no setter on the port.
    for (const char* tag : {"BrakeApplyValve1CBOk", "BrakeApplyValve2CBOk", "BrakeDrainValveCBOk", "BrakeThermistorOK", "BrakeThermistor1Ok",
                            "BrakeThermistor2Ok", "BrakeWearIndicatorOK", "BrakeWearIndicator1Ok", "BrakeWearIndicator2Ok", "SafetySystemBrakeApplyAllowed",
                            "SafetySystemBrakeReleaseAllowed"}) {
        const bool healthy = true;
        dao::bus::instance().publish(tag, &healthy);
    }
    const std::int32_t rotorLockRetracted = 1;
    dao::bus::instance().publish("RotorLockSystemPosition", &rotorLockRetracted);
    // outputs
    permissions().BrakeReleaseAllowed = true;
    status().BrakeState = St::InTransition;
    status().BrakeExpectedState = St::Released;
    status().BrakeOperationRequest = Req::Release;
}

// ======================================================================================================================================
// Cycle
// ======================================================================================================================================
void CBrakeVariant1Impl::start() {  // CBrakeVariant1::Active()
    m_started = true;
    // handlers attached to parameters run once at start-up in the runtime (parameter load)
    BrakeLeakageSlidingWindowTimeParameterUpdate();
    BrakeAccDrainingTimeParameterUpdate();
    ResetToggleCountFilters();
    if (m_BrakeApplyRotorSpeedLimitationEnabled.get()) m_rotor = std::make_unique<CBrakeApplyAllowedRotorSpeedImpl>("brake.rotorspeed");
    // transitions to the initial states
    m_ctrl.start();
    m_expected.start();
    m_supply.start();
    m_actual.start();
    m_monitor.start();
    m_feedback.start();
    Tx_HighAccumulatorPressDelayTimer.start();
    Tx_BrakeApplyTime.restart();
    Tx_BrakeManualModeReconnectTimer.reset();
}

void CBrakeVariant1Impl::tickTimers() {
    for (auto* c : {&Tx_BrakeSupplyValveActivationSlidingWindowTimer, &Tx_BrakeFeedbackStabilizeTimer, &Tx_BrakeSupplyValvePressStableTimer,
                    &Tx_BrakeAccDrainingActivationSlidingWindowTimer})
        c->tick(kDt);
    for (auto* s : {&Tx_LowAccPressStableTime, &Tx_LowAccBrakeStateSettleTime, &Tx_HighAccumulatorPressDelayTimer, &Tx_BrakeReleaseTimer,
                    &Tx_BrakeFeedbackInconsistentTimer, &Tx_BrakeApplyTime, &Tx_BrakeManualModeReconnectTimer})
        s->tick(kDt);
}

void CBrakeVariant1Impl::pollParameterChanges() {
    if (m_seenLeakageWindow != m_BrakeLeakageSlidingWindowTime.get()) BrakeLeakageSlidingWindowTimeParameterUpdate();
    if (m_seenDrainWindow != m_BrakeAccDrainingMaxActivationTime.get()) BrakeAccDrainingTimeParameterUpdate();
    if (m_seenReleasedToggleTime != m_BrakeReleasedToggleCountTime.get() || m_seenAppliedToggleTime != m_BrakeAppliedToggleCountTime.get() ||
        m_seenAppliedToggleCount != m_BrakeAppliedToggleCount.get())
        ResetToggleCountFilters();
}

void CBrakeVariant1Impl::applicationStep() {  // CBrakeVariant1::Scan()
    if (!m_started) start();
    tickTimers();
    pollParameterChanges();
    if (m_rotor) m_rotor->step();  // sub-component: scanned before its parent (ASSUMED order)

    m_ctrl.scan();
    m_supply.scan();
    m_expected.scan();
    m_actual.scan();
    m_feedback.scan();
    m_monitor.scan();
    // BrakeApplyAllowedHandler / BrakeReleaseAllowedHandler
    permissions().BrakeApplyAllowed = IsBrakeApplyAllowedBySafety() && IsBrakeTempOk() && !IsRotorSpeedTooHigh();
    permissions().BrakeApplyNotAllowedReason = ApplyNotAllowedReason();
    permissions().BrakeReleaseAllowed = m_BrakeReleaseAllowedInterfaceUpdated.get() ? m_SafetySystemBrakeReleaseAllowed.get() : true;
    permissions().BrakeReleaseNotAllowedReason = ReleaseNotAllowedReason();

    SuperviseBrakeAppliedInProduction();
    SuperviseHighBrakePressure();
    SuperviseHighAccumulatorPressure();
    SuperviseThermistor();
    SuperviseBrakeWearIndicator();
    SuperviseCircuitBreakers();
    SuperviseBrakeLeakage();
    if (m_BrakeEPitchBySafetyEnabled.get()) SuperviseBrakeApplyTimeout();
    if (m_BrakeValveSupervisionEnabled.get()) SuperviseBrakeValves();
    m_BrakeAccDrainingDurationMonitor.Scan(kDt);
    m_alarm_BrakeDrainingDurationError.set(m_BrakeAccDrainingDurationMonitor.Error());
    SuperviseAccumulatorDrainingTooOften();
    // m_ManBrake*Command.Scan(...): ExternalCommand objects report command feedback to the command interface - no equivalent, not ported.
    DetermineBrakeAppliedTooLong();
    // Sx_BrakeSignalFault, Sx_BrakeAccumulatorPressSignalFault, Sx_BrakePressSignalFault are raised by StatusSignalSupervision inside the
    // runtime's attach(): needs input status - not ported (alarms stay inactive).
}

// ======================================================================================================================================
// Parameter handlers
// ======================================================================================================================================
void CBrakeVariant1Impl::BrakeLeakageSlidingWindowTimeParameterUpdate() {
    m_seenLeakageWindow = m_BrakeLeakageSlidingWindowTime.get();
    m_SupplyValveRunningMean.Init(m_BrakeLeakageSlidingWindowBinTime.get(), m_BrakeLeakageSlidingWindowTime.get(), 0.0);
    Tx_BrakeSupplyValveActivationSlidingWindowTimer.start(m_BrakeLeakageSlidingWindowBinTime.get());
    diag().RunningNumberOfSupplyValveActivations = 0;
    diag().ActivationCounter = 0;
}

void CBrakeVariant1Impl::ResetToggleCountFilters() {
    m_seenReleasedToggleTime = m_BrakeReleasedToggleCountTime.get();
    m_seenAppliedToggleTime = m_BrakeAppliedToggleCountTime.get();
    m_seenAppliedToggleCount = m_BrakeAppliedToggleCount.get();
    m_BrakeReleaseCountMean.Init(kDt, m_BrakeReleasedToggleCountTime.get(), 0.0);
    m_BrakeApplyCountMean.Init(kDt, m_BrakeAppliedToggleCountTime.get(), 0.0);
}

void CBrakeVariant1Impl::BrakeAccDrainingTimeParameterUpdate() {
    m_seenDrainWindow = m_BrakeAccDrainingMaxActivationTime.get();
    m_AccDrainingRunningMean.Init(m_BrakeAccDrainingSlidingWindowBinTime.get(), m_BrakeAccDrainingMaxActivationTime.get(), 0.0);
    Tx_BrakeAccDrainingActivationSlidingWindowTimer.start(m_BrakeAccDrainingSlidingWindowBinTime.get());
    diag().RunningNumberOfBrakeAccDrainingActivations = 0;
    diag().BrakeAccDrainingCounter = 0;
}

// ======================================================================================================================================
// Helpers
// ======================================================================================================================================
bool CBrakeVariant1Impl::IsBrakeApplyAllowedBySafety() const {
    return (!m_BrakeApplyAllowedInterfaceUpdated.get() && !m_BrakeRotorSpeedTooHigh.get()) ||
           (m_BrakeApplyAllowedInterfaceUpdated.get() && m_SafetySystemBrakeApplyAllowed.get());
}
bool CBrakeVariant1Impl::IsBrakeTempOk() const { return !m_alarm_BrakeHotLowBrakePressure.active() && !m_alarm_BrakeHotHighBrakePressure.active(); }
bool CBrakeVariant1Impl::IsRotorSpeedTooHigh() const {
    return m_BrakeApplyRotorSpeedLimitationEnabled.get() && m_rotor && m_rotor->RotorSpeedTooHigh();
}
bool CBrakeVariant1Impl::IsManualApplyRequested() {
    return m_BrakePermissions.get().BrakeApplyAllowed && (m_ManualApplyBrake || m_BrakeManualSwitchApplied.get()) &&
           ((opr().IsServiceMode() && m_MainTurbineCommandOutput.get() != OperationManager::ProductionCmd) || opr().IsAutoService());
}
bool CBrakeVariant1Impl::IsManualReleaseRequested() {
    return ((m_BrakeAccumulatorPress.get() > m_BrakeReleasePressureMinLimit.get()) && (m_ManualReleaseBrake && !m_BrakeManualSwitchApplied.get()) &&
            m_BrakePermissions.get().BrakeReleaseAllowed) ||
           !m_BrakePermissions.get().BrakeApplyAllowed;
}
bool CBrakeVariant1Impl::IsBrakeApplyConditionOk() {
    return m_BrakePermissions.get().BrakeApplyAllowed && m_BrakeManualSwitchApplied.get() && !IsAccPressTooLowToApply() && opr().IsManInTurbine();
}
bool CBrakeVariant1Impl::IsBrakeDrainConditionOk() {
    return m_BrakePermissions.get().BrakeApplyAllowed && m_BrakeDiagnostics.get().BrakeAccumulatorPressTooHigh;
}
bool CBrakeVariant1Impl::IsAccPressLow() const {
    return m_BrakeAccumulatorPress.get() < (m_BrakeStatus.get().BrakeExpectedState == St::Applied ? m_AccumulatorPressureLimitBrakeApplied.get()
                                                                                                  : m_AccumulatorPressureLimitBrakeReleased.get());
}
bool CBrakeVariant1Impl::IsAccPressOk() const {
    return m_BrakeAccumulatorPress.get() > (m_BrakeStatus.get().BrakeExpectedState == St::Applied ? m_AccumulatorPressureLimitBrakeApplied.get()
                                                                                                  : m_AccumulatorPressureLimitBrakeReleased.get()) +
                                               m_AccumulatorPressureHyst.get();
}
bool CBrakeVariant1Impl::IsAccPressTooLowToApply() const { return m_BrakeAccumulatorPress.get() < m_AccumulatorPressureLimitBrakeApplied.get(); }
bool CBrakeVariant1Impl::IsFeedbackPreconditionValid() const {
    return !m_BrakeTestInProgress.get() && (!m_BrakeDiagnostics.get().AccDrainingActive || m_BrakeStatus.get().BrakeExpectedState == St::Applied);
}
bool CBrakeVariant1Impl::CountSupplyValveActivations() const {
    return !m_BrakeTestInProgress.get() && Tx_BrakeReleaseTimer.value() > m_BrakeLeakageBrakeReleaseStableTime.get();
}

BrakeApplyNotAllowedReason CBrakeVariant1Impl::ApplyNotAllowedReason() const {
    using R = BrakeApplyNotAllowedReason;
    if (IsRotorSpeedTooHigh()) return R::RotorSpeedTooHigh;
    if (!IsBrakeTempOk()) return R::TemperatureTooHigh;
    if (!IsBrakeApplyAllowedBySafety()) {
        if (m_BrakeApplyAllowedInterfaceUpdated.get()) {
            const std::uint32_t r = m_SafetySystemBrakeApplyFailReason.get();
            if (r & 0b00001) return R::SafetyRotorSpeedTooHigh;
            if (r & 0b00010) return R::ModeSelectorPositionWrong;
            if (r & 0b00100) return R::PitchAngleTooLow;
            if (r & 0b01000) return R::SignalFaultAwaitingShutdown;
            if (r & 0b10000) return R::AwaitingIdlePitchAngle;
        }
        return R::BlockedBySafety;
    }
    return R::None;
}

BrakeReleaseNotAllowedReason CBrakeVariant1Impl::ReleaseNotAllowedReason() const {
    using R = BrakeReleaseNotAllowedReason;
    if (!m_BrakePermissions.get().BrakeReleaseAllowed) {
        if (m_BrakeReleaseAllowedInterfaceUpdated.get() && (m_SafetySystemBrakeReleaseFailReason.get() & 0b01000)) return R::RotorLockInTransit;
        return R::BlockedBySafety;
    }
    return R::None;
}

void CBrakeVariant1Impl::SetBrakeValves(bool v1, bool v2, bool drain) {
    if (m_BrakeApplyProtocolInterfaceUpdated.get()) {
        requests().SafetySystemBrakeManualControlRequest = true;
        requests().SafetySystemBrakeApplyValve1ManualOpenRequest = v1;
        requests().SafetySystemBrakeApplyValve2ManualOpenRequest = v2;
        requests().SafetySystemBrakeDrainValveManualOpenRequest = drain;
    } else {
        valves().BrakeApplyValve1Open = v1;
        valves().BrakeApplyValve2Open = v2;
        valves().BrakeDrainValveOpen = drain;
    }
}
void CBrakeVariant1Impl::SetBrakeValvesRelease(bool isAutoState) {
    if (m_BrakeApplyProtocolInterfaceUpdated.get() && isAutoState) {
        requests().SafetySystemBrakeManualControlRequest = false;
        requests().SafetySystemBrakeApplyRequest = false;
    } else {
        SetBrakeValves(false, false, true);
    }
    diag().TurbineControlBrakeApplied = false;
    diag().AccDrainingActive = false;
}
void CBrakeVariant1Impl::SetBrakeValvesApply(bool isAutoState) {
    if (m_BrakeApplyProtocolInterfaceUpdated.get() && isAutoState) {
        requests().SafetySystemBrakeManualControlRequest = false;
        requests().SafetySystemBrakeApplyRequest = true;
    } else {
        SetBrakeValves(true, true, false);
    }
    diag().TurbineControlBrakeApplied = true;
    diag().AccDrainingActive = false;
}
void CBrakeVariant1Impl::SetBrakeValvesDrain() {
    SetBrakeValves(true, false, true);
    diag().TurbineControlBrakeApplied = true;
    diag().AccDrainingActive = true;
}

void CBrakeVariant1Impl::SetBrakeApplySupervision(bool isReported) {
    if (m_BrakeApplyErrorSupervisionType.get() == "WarningMode") m_alarm_BrakeApplyError.set(isReported);
    else if (m_BrakeApplyErrorSupervisionType.get() == "AlarmMode") m_alarm_BrakeApplyError1.set(isReported);
}

void CBrakeVariant1Impl::returnState(bool supplyValve, SubOprCtrl::EState s) {
    if (supplyValve) m_BrakeSupplyValveCtrlReturnState.set(SubOprCtrl::COprState(s));
    else m_BrakeCtrlReturnState.set(SubOprCtrl::COprState(s));
}

void CBrakeVariant1Impl::LogBrakeApplied() {
    m_logs.push_back({"Lx_BrakeApplied", {{"SafetySystemBrakeApplied", double(m_SafetySystemBrakeApplied.get())},
                                          {"TurbineControlBrakeApplied", double(m_BrakeDiagnostics.get().TurbineControlBrakeApplied)},
                                          {"BrakeManualSwitchApplied", double(m_BrakeManualSwitchApplied.get())},
                                          {"WindSpeedExpMean100s", m_WindSpeedExpMean100s.get()}}});
}
void CBrakeVariant1Impl::LogBrakeReleased() {
    m_logs.push_back({"Lx_BrakeReleased", {{"SafetySystemBrakeApplied", double(m_SafetySystemBrakeApplied.get())},
                                           {"TurbineControlBrakeApplied", double(m_BrakeDiagnostics.get().TurbineControlBrakeApplied)},
                                           {"BrakeManualSwitchApplied", double(m_BrakeManualSwitchApplied.get())},
                                           {"WindSpeedExpMean100s", m_WindSpeedExpMean100s.get()}}});
}

// ======================================================================================================================================
// Manual commands
// ======================================================================================================================================
void CBrakeVariant1Impl::ManualApplyBrakeCmd() { m_ManualApplyBrake = true; m_ManualReleaseBrake = false; }
void CBrakeVariant1Impl::ManualReleaseBrakeCmd() { m_ManualApplyBrake = false; m_ManualReleaseBrake = true; }

void CBrakeVariant1Impl::setManualRequest(bool v1, bool v2, bool drain, bool supply, double fmin, double fmax, double pmin, double pmax) {
    m_ManualValveCtrl = true;
    m_ManualOpenApplyValve1 = v1; m_ManualOpenApplyValve2 = v2; m_ManualOpenDrainValve = drain; m_ManualOpenSupplyValve = supply;
    m_ManualHydrFlowMin = fmin; m_ManualHydrFlowMax = fmax; m_ManualHydrPressMin = pmin; m_ManualHydrPressMax = pmax;
}
namespace HS = Hydraulics::HydrStation::Interface;

// The single-valve commands keep the other targets at their CURRENT feedback / outputs (see the runtime). The target of the commanded valve
// is applied after takeOverCurrentValves().
void CBrakeVariant1Impl::takeOverCurrentValves() {
    setManualRequest(m_BrakeApplyValve1Opened.get(), m_BrakeApplyValve2Opened.get(), m_BrakeDrainValveOpened.get(), m_BrakeValves.get().BrakeSupplyValveOpen,
                     m_HydrFlowMinRequest.get(), m_HydrFlowMaxRequest.get(), m_HydrPressMinRequest.get(), m_HydrPressMaxRequest.get());
}
void CBrakeVariant1Impl::ManualOpenSupplyValveCmd() {
    setManualRequest(m_BrakeApplyValve1Opened.get(), m_BrakeApplyValve2Opened.get(), m_BrakeDrainValveOpened.get(), true,
                     m_BrakeAccumulatorFlowRequest.get(), HS::DontCareMaxFlow, m_BrakeAccumulatorPressureMaxLimit.get(), HS::DontCareMaxPress);
}
void CBrakeVariant1Impl::ManualCloseSupplyValveCmd() {
    setManualRequest(m_BrakeApplyValve1Opened.get(), m_BrakeApplyValve2Opened.get(), m_BrakeDrainValveOpened.get(), false, HS::DontCareMinFlow,
                     HS::DontCareMaxFlow, HS::DontCareMinPress, HS::DontCareMaxPress);
}
void CBrakeVariant1Impl::ManualOpenApplyValve1Cmd() { takeOverCurrentValves(); m_ManualOpenApplyValve1 = true; }
void CBrakeVariant1Impl::ManualCloseApplyValve1Cmd() { takeOverCurrentValves(); m_ManualOpenApplyValve1 = false; }
void CBrakeVariant1Impl::ManualOpenApplyValve2Cmd() { takeOverCurrentValves(); m_ManualOpenApplyValve2 = true; }
void CBrakeVariant1Impl::ManualCloseApplyValve2Cmd() { takeOverCurrentValves(); m_ManualOpenApplyValve2 = false; }
void CBrakeVariant1Impl::ManualOpenDrainValveCmd() { takeOverCurrentValves(); m_ManualOpenDrainValve = true; }
void CBrakeVariant1Impl::ManualCloseDrainValveCmd() { takeOverCurrentValves(); m_ManualOpenDrainValve = false; }

void CBrakeVariant1Impl::StartAccTestValveControlCmd() {
    setManualRequest(false, false, false, true, m_BrakeAccumulatorFlowRequest.get(), HS::DontCareMaxFlow, m_BrakeAccumulatorPressureMaxLimit.get(), HS::DontCareMaxPress);
}
void CBrakeVariant1Impl::PerformAccTestValveControlCmd() {
    setManualRequest(true, true, true, false, HS::DontCareMinFlow, HS::DontCareMaxFlow, HS::DontCareMinPress, HS::DontCareMaxPress);
}
void CBrakeVariant1Impl::StartSupplyValveTestValveControlCmd() {
    setManualRequest(false, false, true, false, HS::DontCareMinFlow, HS::DontCareMaxFlow, HS::DontCareMinPress, HS::DontCareMaxPress);
}
void CBrakeVariant1Impl::StartApplyValve1TestValveControlCmd() {
    setManualRequest(true, false, false, false, HS::DontCareMinFlow, HS::DontCareMaxFlow, HS::DontCareMinPress, HS::DontCareMaxPress);
}
void CBrakeVariant1Impl::StartApplyValve2TestValveControlCmd() {
    setManualRequest(false, true, false, false, HS::DontCareMinFlow, HS::DontCareMaxFlow, HS::DontCareMinPress, HS::DontCareMaxPress);
}
void CBrakeVariant1Impl::StartDrainValveTestValveControlCmd() {
    setManualRequest(true, true, false, false, HS::DontCareMinFlow, HS::DontCareMaxFlow, HS::DontCareMinPress, HS::DontCareMaxPress);
}
void CBrakeVariant1Impl::PerformDrainValveTestValveControlCmd() {
    setManualRequest(false, false, true, false, HS::DontCareMinFlow, HS::DontCareMaxFlow, HS::DontCareMinPress, HS::DontCareMaxPress);
}
void CBrakeVariant1Impl::StartRebuildPressureValveControlCmd() {
    setManualRequest(false, false, true, true, m_BrakeAccumulatorFlowRequest.get(), HS::DontCareMaxFlow, m_BrakeAccumulatorPressureMaxLimit.get(), HS::DontCareMaxPress);
}

// ======================================================================================================================================
// BrakeCtrl HSM
// ======================================================================================================================================
void CBrakeVariant1Impl::BrakeCtrlNormal_entry() { returnState(false, SubOprCtrl::Auto); }
void CBrakeVariant1Impl::BrakeCtrlNormal_scan() {
    if (opr() == SubOprCtrl::StopCmd) returnState(false, SubOprCtrl::Stopped);
    else if (opr() == SubOprCtrl::AutoCmd) returnState(false, SubOprCtrl::Auto);
    else if (opr() == SubOprCtrl::ManCmd) { m_ctrl.trans(Hx_BrakeCtrlManual); return; }
    if (m_BrakeTestInProgress.get()) { m_ctrl.trans(Hx_BrakeCtrlInactive); return; }
}
void CBrakeVariant1Impl::BrakeCtrlInactive_entry() { SetBrakeValvesRelease(true); }
void CBrakeVariant1Impl::BrakeCtrlInactive_scan() {
    if (!m_BrakeTestInProgress.get()) { m_ctrl.trans(Hx_BrakeCtrlNormal); return; }
}
void CBrakeVariant1Impl::BrakeCtrlNormalRelease_entry() {
    status().BrakeOperationRequest = Req::Release;
    SetBrakeValvesRelease(true);
}
void CBrakeVariant1Impl::BrakeCtrlNormalRelease_scan() {
    if (IsBrakeApplyConditionOk()) { m_ctrl.trans(Hx_BrakeCtrlNormalApply); return; }
    else if (IsBrakeDrainConditionOk()) { m_ctrl.trans(Hx_BrakeCtrlNormalDrainAccPress); return; }
}
void CBrakeVariant1Impl::BrakeCtrlNormalApply_entry() {
    status().BrakeOperationRequest = Req::Apply;
    SetBrakeValvesApply(true);
}
void CBrakeVariant1Impl::BrakeCtrlNormalApply_scan() {
    if (!m_BrakePermissions.get().BrakeApplyAllowed || (!m_BrakeManualSwitchApplied.get() && m_BrakePermissions.get().BrakeReleaseAllowed)) {
        m_ctrl.trans(Hx_BrakeCtrlNormalRelease);
        return;
    }
}
void CBrakeVariant1Impl::BrakeCtrlNormalDrainAccPress_entry() {
    diag().BrakeAccDrainingCounter += 1;
    status().BrakeOperationRequest = Req::Drain;
    SetBrakeValvesDrain();
}
void CBrakeVariant1Impl::BrakeCtrlNormalDrainAccPress_scan() {
    if (IsBrakeApplyConditionOk()) { m_ctrl.trans(Hx_BrakeCtrlNormalApply); return; }
    else if (!IsBrakeDrainConditionOk()) { m_ctrl.trans(Hx_BrakeCtrlNormalRelease); return; }
}
void CBrakeVariant1Impl::BrakeCtrlManual_entry() {
    returnState(false, SubOprCtrl::Manual);
    diag().AccDrainingActive = false;
    m_ManualWaitingForReconnect = false;
    m_LastServiceMode = opr().ActualServiceMode();
}
void CBrakeVariant1Impl::BrakeCtrlManual_scan() {
    // Start timer on falling edge: leaving service mode.
    if (opr() != SubOprCtrl::ManCmd && !m_ManualWaitingForReconnect) {
        if ((m_LastServiceMode != opr().ActualServiceMode() && !opr().IsServiceMode()) && !opr().IsAutoService()) {
            m_ManualWaitingForReconnect = true;
            Tx_BrakeManualModeReconnectTimer.reset();
            Tx_BrakeManualModeReconnectTimer.start();
        } else {
            m_ctrl.trans(Hx_BrakeCtrlNormal);  // going out of ManCmd without a falling edge of service
            return;
        }
    }
    if (m_ManualWaitingForReconnect) {  // waiting for service reconnection
        if (Tx_BrakeManualModeReconnectTimer.value() > m_BrakeManualModeReconnectTime.get() || (opr().IsServiceMode() && opr() == SubOprCtrl::ManCmd)) {
            Tx_BrakeManualModeReconnectTimer.stop();
            Tx_BrakeManualModeReconnectTimer.reset();
            m_ManualWaitingForReconnect = false;
        }
    }
    m_LastServiceMode = opr().ActualServiceMode();
}
void CBrakeVariant1Impl::BrakeCtrlManual_exit() { m_ManualApplyBrake = false; m_ManualReleaseBrake = false; m_ManualValveCtrl = false; }
void CBrakeVariant1Impl::BrakeCtrlManualValveCtrl_scan() {
    if (IsManualReleaseRequested()) { m_ctrl.trans(Hx_BrakeCtrlManualRelease); return; }
    else if (IsManualApplyRequested() && !IsAccPressTooLowToApply()) { m_ctrl.trans(Hx_BrakeCtrlManualApply); return; }
    if (m_ManualValveCtrl) {
        SetBrakeValves(m_ManualOpenApplyValve1, m_ManualOpenApplyValve2, m_ManualOpenDrainValve);
        diag().TurbineControlBrakeApplied =
            (m_ManualOpenApplyValve1 || m_ManualOpenApplyValve2) &&
            (!m_ManualOpenDrainValve || (m_BrakeAccumulatorPress.get() > m_BrakeAccumulatorPressureMaxLimit.get()));
    }
}
void CBrakeVariant1Impl::BrakeCtrlManualValveCtrl_exit() {
    m_ManualValveCtrl = false;
    if (!m_ManualApplyBrake) SetBrakeValvesRelease(false);
}
void CBrakeVariant1Impl::BrakeCtrlManualRelease_entry() {
    status().BrakeOperationRequest = Req::ManualRelease;
    SetBrakeValvesRelease(false);
}
void CBrakeVariant1Impl::BrakeCtrlManualRelease_scan() {
    if (!IsManualReleaseRequested() || m_ManualValveCtrl) { m_ctrl.trans(Hx_BrakeCtrlManualValveCtrl); return; }
}
void CBrakeVariant1Impl::BrakeCtrlManualRelease_exit() { m_ManualReleaseBrake = false; }
void CBrakeVariant1Impl::BrakeCtrlManualApply_entry() {
    m_ManualBrakeSwitchValue = m_BrakeManualSwitchApplied.get();
    status().BrakeOperationRequest = Req::ManualApply;
    SetBrakeValvesApply(false);
}
void CBrakeVariant1Impl::BrakeCtrlManualApply_scan() {
    if (m_ManualBrakeSwitchValue != m_BrakeManualSwitchApplied.get() && !m_BrakeManualSwitchApplied.get() &&
        (m_BrakeAccumulatorPress.get() > m_BrakeReleasePressureMinLimit.get()) && m_BrakePermissions.get().BrakeReleaseAllowed) {
        m_ctrl.trans(Hx_BrakeCtrlManualRelease);
        return;
    }
    if (!m_ManualWaitingForReconnect && (!IsManualApplyRequested() || m_ManualValveCtrl)) { m_ctrl.trans(Hx_BrakeCtrlManualValveCtrl); return; }
}
void CBrakeVariant1Impl::BrakeCtrlManualApply_exit() {
    // leaving "Applied": release by closing both apply valves and opening the drain valve, except when going to manual valve control
    if (!m_ManualValveCtrl) SetBrakeValvesRelease(false);
    m_ManualApplyBrake = false;
}

// ======================================================================================================================================
// BrakeSupplyValveCtrl HSM
// ======================================================================================================================================
void CBrakeVariant1Impl::BrakeSupplyValveCtrlNormal_scan() {
    if (opr() == SubOprCtrl::ManCmd) returnState(true, SubOprCtrl::Manual);
    else if (opr() == SubOprCtrl::StopCmd) returnState(true, SubOprCtrl::Stopped);
    else if (opr() == SubOprCtrl::AutoCmd) returnState(true, SubOprCtrl::Auto);
    if (m_ManualValveCtrl) { m_supply.trans(Hx_BrakeSupplyValveCtrlManual); return; }
    if (m_BrakeTestInProgress.get()) { m_supply.trans(Hx_BrakeSupplyValveCtrlNormalInactive); return; }
}
void CBrakeVariant1Impl::BrakeSupplyValveCtrlNormalInactive_scan() {
    if (!m_BrakeTestInProgress.get()) { m_supply.trans(Hx_BrakeSupplyValveCtrlNormalClosed); return; }
}
void CBrakeVariant1Impl::BrakeSupplyValveCtrlNormalClosed_entry() {
    valves().BrakeSupplyValveOpen = false;
    m_HydrFlowMinRequest.set(HS::DontCareMinFlow);
    m_HydrFlowMaxRequest.set(HS::DontCareMaxFlow);
    m_HydrPressMinRequest.set(HS::DontCareMinPress);
    m_HydrPressMaxRequest.set(HS::DontCareMaxPress);
    m_HydrSupplyRequest.set(false);
    Tx_BrakeSupplyValvePressStableTimer.start(m_BrakeSupplyValvePressStableTime.get());
}
void CBrakeVariant1Impl::BrakeSupplyValveCtrlNormalClosed_scan() {
    if (m_BrakeAccumulatorPress.get() > m_BrakeSupplyValvePressReleasedLimit.get()) Tx_BrakeSupplyValvePressStableTimer.restart();
    const St expected = m_BrakeStatus.get().BrakeExpectedState;
    if ((expected == St::Applied && m_BrakeAccumulatorPress.get() <= m_BrakeSupplyValvePressAppliedLimit.get()) ||
        (expected == St::Released && Tx_BrakeSupplyValvePressStableTimer.timeout() && !m_BrakeDiagnostics.get().AccDrainingActive)) {
        m_supply.trans(Hx_BrakeSupplyValveCtrlNormalOpened);
        return;
    }
}
void CBrakeVariant1Impl::BrakeSupplyValveCtrlNormalClosed_exit() {
    Tx_BrakeSupplyValvePressStableTimer.stop();
    Tx_BrakeSupplyValvePressStableTimer.reset();
}
void CBrakeVariant1Impl::BrakeSupplyValveCtrlNormalOpened_entry() {
    valves().BrakeSupplyValveOpen = true;
    m_HydrFlowMinRequest.set(m_BrakeAccumulatorFlowRequest.get());
    m_HydrFlowMaxRequest.set(HS::DontCareMaxFlow);
    m_HydrPressMinRequest.set(m_BrakeAccumulatorPressureMaxLimit.get());
    m_HydrPressMaxRequest.set(HS::DontCareMaxPress);
    m_HydrSupplyRequest.set(true);
    if (CountSupplyValveActivations()) diag().ActivationCounter++;
}
void CBrakeVariant1Impl::BrakeSupplyValveCtrlNormalOpened_scan() {
    const St expected = m_BrakeStatus.get().BrakeExpectedState;
    if ((expected == St::Applied && m_BrakeAccumulatorPress.get() > m_BrakeSupplyValvePressAppliedLimit.get() + m_BrakeSupplyValvePressHyst.get()) ||
        (expected == St::Released && m_BrakeAccumulatorPress.get() > m_BrakeSupplyValvePressReleasedLimit.get() + m_BrakeSupplyValvePressHyst.get())) {
        m_supply.trans(Hx_BrakeSupplyValveCtrlNormalClosed);
        return;
    }
}
void CBrakeVariant1Impl::BrakeSupplyValveCtrlManual_entry() { returnState(true, SubOprCtrl::Manual); }
void CBrakeVariant1Impl::BrakeSupplyValveCtrlManual_scan() {
    if (!m_ManualValveCtrl) { m_supply.trans(Hx_BrakeSupplyValveCtrlNormal); return; }
    valves().BrakeSupplyValveOpen = m_ManualOpenSupplyValve;
    m_HydrSupplyRequest.set(m_ManualOpenSupplyValve);
    m_HydrFlowMinRequest.set(m_ManualHydrFlowMin);
    m_HydrFlowMaxRequest.set(m_ManualHydrFlowMax);
    m_HydrPressMinRequest.set(m_ManualHydrPressMin);
    m_HydrPressMaxRequest.set(m_ManualHydrPressMax);
}

// ======================================================================================================================================
// BrakeExpectedState / BrakeActualState HSMs
// ======================================================================================================================================
void CBrakeVariant1Impl::BrakeExpectedStateCtrlReleased_entry() {
    status().BrakeExpectedState = St::Released;
    Tx_BrakeReleaseTimer.restart();
}
void CBrakeVariant1Impl::BrakeExpectedStateCtrlReleased_scan() {
    if (m_BrakeDiagnostics.get().TurbineControlBrakeApplied || m_SafetySystemBrakeApplied.get() || m_BrakeDiagnostics.get().AccDrainingActive) {
        m_expected.trans(Hx_BrakeExpectedStateCtrlApplied);
        return;
    }
}
void CBrakeVariant1Impl::BrakeExpectedStateCtrlReleased_exit() { Tx_BrakeReleaseTimer.stop(); Tx_BrakeReleaseTimer.reset(); }
void CBrakeVariant1Impl::BrakeExpectedStateCtrlApplied_entry() { status().BrakeExpectedState = St::Applied; }
void CBrakeVariant1Impl::BrakeExpectedStateCtrlApplied_scan() {
    if (!m_BrakeDiagnostics.get().TurbineControlBrakeApplied && !m_SafetySystemBrakeApplied.get() && !m_BrakeDiagnostics.get().AccDrainingActive) {
        m_expected.trans(Hx_BrakeExpectedStateCtrlReleased);
        return;
    }
}

void CBrakeVariant1Impl::BrakeActualStateUndefined_entry() {
    status().BrakeFeedbackApplied = false;
    status().BrakeFeedbackReleased = false;
    status().BrakeState = St::InTransition;
    m_ModeSelectorLEDFlashingRequest.set(true);
    m_MotorModeAllowed.set(false);
}
void CBrakeVariant1Impl::BrakeActualStateUndefined_scan() {
    const double p = m_BrakePress.get();
    if (p > (m_BrakeFeedbackAppliedPress.get() + m_BrakeFeedbackAppliedPressHyst.get()) && brakePressValid()) { m_actual.trans(Hx_BrakeActualStateApplied); return; }
    else if (p < (m_BrakeFeedbackReleasedPress.get() - m_BrakeFeedbackReleasedPressHyst.get()) && brakePressValid()) { m_actual.trans(Hx_BrakeActualStateReleased); return; }
}
void CBrakeVariant1Impl::BrakeActualStateReleased_entry() {
    status().BrakeFeedbackApplied = false;
    status().BrakeFeedbackReleased = true;
    status().BrakeState = St::Released;
    m_ModeSelectorLEDFlashingRequest.set(false);
    m_MotorModeAllowed.set(true);
    LogBrakeReleased();
}
void CBrakeVariant1Impl::BrakeActualStateReleased_scan() {
    if (m_BrakePress.get() > m_BrakeFeedbackReleasedPress.get() || !brakePressValid()) { m_actual.trans(Hx_BrakeActualStateUndefined); return; }
}
void CBrakeVariant1Impl::BrakeActualStateApplied_entry() {
    status().BrakeFeedbackApplied = true;
    status().BrakeFeedbackReleased = false;
    status().BrakeState = St::Applied;
    m_ModeSelectorLEDFlashingRequest.set(true);
    m_MotorModeAllowed.set(false);
    LogBrakeApplied();
}
void CBrakeVariant1Impl::BrakeActualStateApplied_scan() {
    if (m_BrakePress.get() < m_BrakeFeedbackAppliedPress.get() || !brakePressValid()) { m_actual.trans(Hx_BrakeActualStateUndefined); return; }
}

// ======================================================================================================================================
// BrakeFeedback HSM
// ======================================================================================================================================
void CBrakeVariant1Impl::BrakeFeedbackIdle_entry() { SetBrakeApplySupervision(false); m_alarm_BrakeReleaseError.set(false); }
void CBrakeVariant1Impl::BrakeFeedbackIdle_scan() {
    if (IsFeedbackPreconditionValid()) { m_feedback.trans(Hx_BrakeFeedbackSupervise); return; }
}
void CBrakeVariant1Impl::BrakeFeedbackSupervise_entry() {
    m_BrakeFeedbackCurrent = m_BrakeStatus.get().BrakeExpectedState;
    SetBrakeApplySupervision(false);
    m_alarm_BrakeReleaseError.set(false);
    m_BrakeApplyErrorAcousticSignallingRequest.set(eDeactivateSignalReq);
}
void CBrakeVariant1Impl::BrakeFeedbackSupervise_scan() {
    if (!IsFeedbackPreconditionValid()) { m_feedback.trans(Hx_BrakeFeedbackIdle); return; }
    if (m_BrakeFeedbackCurrent != m_BrakeStatus.get().BrakeExpectedState) {
        m_feedback.trans(Hx_BrakeFeedbackSupervise);  // to self: re-initialise and supervise the new expected state
    }
}
void CBrakeVariant1Impl::BrakeFeedbackSuperviseStabilize_entry() {
    Tx_BrakeFeedbackStabilizeTimer.start(m_BrakeStatus.get().BrakeExpectedState == St::Released ? m_BrakeReleasePressStableTime.get()
                                                                                                 : m_BrakeApplyPressStableTime.get());
}
void CBrakeVariant1Impl::BrakeFeedbackSuperviseStabilize_scan() {
    if (Tx_BrakeFeedbackStabilizeTimer.timeout()) { m_feedback.trans(Hx_BrakeFeedbackSuperviseCount); return; }
}
void CBrakeVariant1Impl::BrakeFeedbackSuperviseCount_entry() {
    m_BrakeReleaseCountMean.Reset(0.0);
    m_BrakeApplyCountMean.Reset(0.0);
    m_BrakeFeedbackInconsistent = false;
}
void CBrakeVariant1Impl::BrakeFeedbackSuperviseCount_scan() {
    const St expected = m_BrakeStatus.get().BrakeExpectedState, actual = m_BrakeStatus.get().BrakeState;
    if (!m_BrakeFeedbackInconsistent) {
        if (expected == St::Applied) {
            if (actual != St::Applied) { m_BrakeFeedbackInconsistent = true; m_BrakeApplyCountMean.Scan(1.0); }
            else m_BrakeApplyCountMean.Scan(0.0);
        } else {
            if (actual != St::Released) { m_BrakeFeedbackInconsistent = true; m_BrakeReleaseCountMean.Scan(1.0); }
            else m_BrakeReleaseCountMean.Scan(0.0);
        }
    } else {
        if (expected == St::Applied) m_BrakeApplyCountMean.Scan(0.0);
        else m_BrakeReleaseCountMean.Scan(0.0);
        if ((expected == St::Applied && actual == St::Applied) || (expected == St::Released && actual == St::Released)) m_BrakeFeedbackInconsistent = false;
    }
}
void CBrakeVariant1Impl::BrakeFeedbackSuperviseCountOk_entry() { Tx_BrakeFeedbackInconsistentTimer.restart(); }
void CBrakeVariant1Impl::BrakeFeedbackSuperviseCountOk_scan() {
    const St expected = m_BrakeStatus.get().BrakeExpectedState, actual = m_BrakeStatus.get().BrakeState;
    if ((expected == St::Applied && actual == St::Applied) || (expected == St::Released && actual == St::Released)) Tx_BrakeFeedbackInconsistentTimer.restart();
    if (Tx_BrakeFeedbackInconsistentTimer.value() > m_BrakeFeedbackErrorStableTime.get() ||
        (expected == St::Applied && std::ceil(static_cast<float>(m_BrakeApplyCountMean.Sum())) >= m_BrakeAppliedToggleCount.get()) ||
        (expected == St::Released && std::ceil(static_cast<float>(m_BrakeReleaseCountMean.Sum())) >= m_BrakeReleasedToggleCount.get())) {
        m_feedback.trans(Hx_BrakeFeedbackSuperviseCountError);
        return;
    }
}
void CBrakeVariant1Impl::BrakeFeedbackSuperviseCountError_entry() {
    if (m_BrakeStatus.get().BrakeExpectedState == St::Applied) {
        SetBrakeApplySupervision(true);
        m_alarm_BrakeReleaseError.set(false);
        m_BrakeApplyErrorAcousticSignallingRequest.set(eCautionSignalReq);
    } else {
        SetBrakeApplySupervision(false);
        m_alarm_BrakeReleaseError.set(true);
        m_BrakeApplyErrorAcousticSignallingRequest.set(eDeactivateSignalReq);
    }
}
void CBrakeVariant1Impl::BrakeFeedbackSuperviseCountError_scan() {
    const St expected = m_BrakeStatus.get().BrakeExpectedState, actual = m_BrakeStatus.get().BrakeState;
    if ((expected == St::Applied && actual == St::Applied && std::ceil(static_cast<float>(m_BrakeApplyCountMean.Sum())) < m_BrakeAppliedToggleCount.get()) ||
        (expected == St::Released && actual == St::Released && std::ceil(static_cast<float>(m_BrakeReleaseCountMean.Sum())) < m_BrakeReleasedToggleCount.get())) {
        m_feedback.trans(Hx_BrakeFeedbackSuperviseCountOk);
        return;
    }
}
void CBrakeVariant1Impl::BrakeFeedbackSuperviseCountError_exit() {
    SetBrakeApplySupervision(false);
    m_alarm_BrakeReleaseError.set(false);
    m_BrakeApplyErrorAcousticSignallingRequest.set(eDeactivateSignalReq);
}

// ======================================================================================================================================
// MonitorLowAccPress HSM
// ======================================================================================================================================
void CBrakeVariant1Impl::MonitorLowAccPressInactive_entry() {
    m_BrakeMonitorState = m_BrakeStatus.get().BrakeExpectedState;
    m_alarm_BrakeAccumulatorPressLow.set(false);
    m_alarm_BrakeAccumulatorPressLowManInNacelle.set(false);
    m_BrakePressLowAcousticSignallingRequest.set(eDeactivateSignalReq);
    Tx_LowAccBrakeStateSettleTime.restart();
}
void CBrakeVariant1Impl::MonitorLowAccPressInactive_scan() {
    if (m_BrakeStatus.get().BrakeExpectedState != m_BrakeMonitorState) { m_monitor.trans(Hx_MonitorLowAccPressInactive); return; }
    if (!m_BrakeTestInProgress.get() && Tx_LowAccBrakeStateSettleTime.value() > m_BrakeStateSettleTime.get()) m_monitor.trans(Hx_MonitorLowAccPressSuperviseOk);
}
void CBrakeVariant1Impl::MonitorLowAccPressSuperviseOk_entry() {
    m_alarm_BrakeAccumulatorPressLow.set(false);
    m_alarm_BrakeAccumulatorPressLowManInNacelle.set(false);
    m_BrakePressLowAcousticSignallingRequest.set(eDeactivateSignalReq);
    Tx_LowAccPressStableTime.restart();
}
void CBrakeVariant1Impl::MonitorLowAccPressSuperviseOk_scan() {
    if (m_BrakeTestInProgress.get() || m_BrakeStatus.get().BrakeExpectedState != m_BrakeMonitorState) { m_monitor.trans(Hx_MonitorLowAccPressInactive); return; }
    if (!IsAccPressLow()) Tx_LowAccPressStableTime.restart();
    else if (Tx_LowAccPressStableTime.value() > m_PressureSupervisionTime.get()) { m_monitor.trans(Hx_MonitorLowAccPressSuperviseLow); return; }
}
void CBrakeVariant1Impl::MonitorLowAccPressSuperviseLow_entry() {
    m_alarm_BrakeAccumulatorPressLow.set(true);
    m_alarm_BrakeAccumulatorPressLowManInNacelle.set(false);
    m_BrakePressLowAcousticSignallingRequest.set(eDeactivateSignalReq);
}
void CBrakeVariant1Impl::MonitorLowAccPressSuperviseLow_scan() {
    if (m_BrakeTestInProgress.get() || m_BrakeStatus.get().BrakeExpectedState != m_BrakeMonitorState) { m_monitor.trans(Hx_MonitorLowAccPressInactive); return; }
    if (IsAccPressOk()) { m_monitor.trans(Hx_MonitorLowAccPressSuperviseOk); return; }
    if (opr().ActualPointOfOperation() == SubOprCtrl::ePointOfOperationLocalNacelle) {
        m_alarm_BrakeAccumulatorPressLowManInNacelle.set(true);
        m_BrakePressLowAcousticSignallingRequest.set(eCautionSignalReq);
    } else {
        m_alarm_BrakeAccumulatorPressLowManInNacelle.set(false);
        m_BrakePressLowAcousticSignallingRequest.set(eDeactivateSignalReq);
    }
}

// ======================================================================================================================================
// Supervisions
// ======================================================================================================================================
void CBrakeVariant1Impl::SuperviseCircuitBreakers() {
    if (m_BrakeValvesCBFeedbackInstalled.get()) {
        m_alarm_BrakeDrainValveCBActivated.set(!m_BrakeDrainValveCBOk.get());
        m_alarm_BrakeApplyValve1CBActivated.set(!m_BrakeApplyValve1CBOk.get());
        m_alarm_BrakeApplyValve2CBActivated.set(!m_BrakeApplyValve2CBOk.get());
        m_BrakeApplyValvesCBAcousticSignallingRequest.set((!m_BrakeApplyValve1CBOk.get() && !m_BrakeApplyValve2CBOk.get()) ? eCautionSignalReq : eDeactivateSignalReq);
    }
}
void CBrakeVariant1Impl::SuperviseThermistor() {
    const bool two = m_BrakeThermistorTwoSignalsInstalled.get();
    if ((!m_BrakeThermistorOK.get() && !two) || ((!m_BrakeThermistor1Ok.get() || !m_BrakeThermistor2Ok.get()) && two)) {
        m_BrakeHotAcousticSignallingRequest.set(eCautionSignalReq);
        if (m_BrakePress.get() <= m_ThermistorPressureLimit.get()) m_alarm_BrakeHotLowBrakePressure.set(true);
        else m_alarm_BrakeHotHighBrakePressure.set(true);
    } else {
        m_alarm_BrakeHotLowBrakePressure.set(false);
        m_alarm_BrakeHotHighBrakePressure.set(false);
        m_BrakeHotAcousticSignallingRequest.set(eDeactivateSignalReq);
    }
}
void CBrakeVariant1Impl::SuperviseBrakeWearIndicator() {
    const bool two = m_BrakeWearIndicatorTwoSignalsInstalled.get();
    if ((!two && !m_BrakeWearIndicatorOK.get()) || (two && (!m_BrakeWearIndicator1Ok.get() || !m_BrakeWearIndicator2Ok.get()))) {
        m_alarm_BrakeWorn.set(true);
        m_BrakeWornAcousticSignallingRequest.set(eCautionSignalReq);
    } else {
        m_alarm_BrakeWorn.set(false);
        m_BrakeWornAcousticSignallingRequest.set(eDeactivateSignalReq);
    }
}
void CBrakeVariant1Impl::SuperviseHighAccumulatorPressure() {
    if (m_BrakeAccumulatorPress.get() <= m_BrakeAccumulatorPressureMaxLimit.get()) {
        Tx_HighAccumulatorPressDelayTimer.restart();
        if (m_BrakeAccumulatorPress.get() < (m_BrakeAccumulatorPressureMaxLimit.get() - m_BrakeAccumulatorPressureMaxLimitHyst.get())) {
            m_alarm_BrakeAccumulatorPressTooHigh.set(false);
            diag().BrakeAccumulatorPressTooHigh = false;
        }
    } else if (Tx_HighAccumulatorPressDelayTimer.value() > m_ThermalConditionStabilizeTime.get()) {
        m_alarm_BrakeAccumulatorPressTooHigh.set(true);
        diag().BrakeAccumulatorPressTooHigh = true;
    }
}
legacy::ECondition CBrakeVariant1Impl::BrakePressureHighMonitor() {
    if (m_BrakePress.get() > m_BrakePressureHigh.get()) return legacy::eError;
    else if (m_BrakePress.get() < (m_BrakePressureHigh.get() - m_BrakePressureHighHyst.get())) return legacy::eOkImmediate;
    return legacy::eUnchanged;
}
legacy::ECondition CBrakeVariant1Impl::BrakeAccDrainingDurationMonitor() {
    return m_BrakeDiagnostics.get().AccDrainingActive ? legacy::eError : legacy::eOkImmediate;
}
void CBrakeVariant1Impl::SuperviseHighBrakePressure() {
    m_BrakePressureHighMonitor.Scan(kDt);
    m_alarm_BrakePressureTooHigh.set(m_BrakePressureHighMonitor.Error());
}
void CBrakeVariant1Impl::SuperviseBrakeAppliedInProduction() {
    m_alarm_BrakeAppliedInProductionState.set(m_BrakeStatus.get().BrakeExpectedState == St::Applied &&
                                              m_MainTurbineState.get() == OperationManager::Production);
}
void CBrakeVariant1Impl::SuperviseBrakeApplyTimeout() {
    m_BrakeSafetySystemAlarmDetected.set(m_SafetySystemBrakeAppliedEPitchActivate.get());
    m_alarm_BrakeEmergencyPitchActivated.set(m_BrakeSafetySystemAlarmDetected.get());
}
void CBrakeVariant1Impl::SuperviseBrakeLeakage() {
    // activations are counted in bins to be able to use the running mean filter (it holds at most 1000 values)
    if (Tx_BrakeSupplyValveActivationSlidingWindowTimer.timeout()) {
        m_SupplyValveRunningMean.Scan(static_cast<double>(diag().ActivationCounter));
        diag().RunningNumberOfSupplyValveActivations = static_cast<std::uint32_t>(m_SupplyValveRunningMean.Sum() + 0.5);
        diag().ActivationCounter = 0;
        Tx_BrakeSupplyValveActivationSlidingWindowTimer.restart();
    }
    const std::uint32_t n = diag().RunningNumberOfSupplyValveActivations;
    if (n > m_BrakeLeakageLevel1.get()) {
        if (n > m_BrakeLeakageLevel2.get()) {
            m_alarm_BrakeLeakageLevel1.set(false);
            m_alarm_BrakeLeakageLevel2.set(true);
        } else {
            m_alarm_BrakeLeakageLevel1.set(true);
            if (n < (m_BrakeLeakageLevel2.get() - m_BrakeLeakageLevel2Hyst.get())) m_alarm_BrakeLeakageLevel2.set(false);
        }
    } else if (n < (m_BrakeLeakageLevel1.get() - m_BrakeLeakageLevel1Hyst.get())) {
        m_alarm_BrakeLeakageLevel1.set(false);
        m_alarm_BrakeLeakageLevel2.set(false);
    }
}
void CBrakeVariant1Impl::SuperviseAccumulatorDrainingTooOften() {
    if (Tx_BrakeAccDrainingActivationSlidingWindowTimer.timeout()) {
        m_AccDrainingRunningMean.Scan(static_cast<double>(diag().BrakeAccDrainingCounter));
        diag().RunningNumberOfBrakeAccDrainingActivations = static_cast<std::uint32_t>(m_AccDrainingRunningMean.Sum() + 0.5);
        diag().BrakeAccDrainingCounter = 0;
        Tx_BrakeAccDrainingActivationSlidingWindowTimer.restart();
    }
    m_alarm_BrakeAccDrainingTooOften.set(diag().RunningNumberOfBrakeAccDrainingActivations > m_BrakeAccDrainingMaxCount.get());
}
void CBrakeVariant1Impl::SuperviseBrakeValves() {
    m_alarm_BrakeApplyValve1Faulty.set(m_BrakeApplyValve1Faulty.get());
    m_BrakeApplyValve1FaultyAcousticSignallingRequest.set(m_BrakeApplyValve1Faulty.get() ? eCautionSignalReq : eDeactivateSignalReq);
    m_alarm_BrakeApplyValve2Faulty.set(m_BrakeApplyValve2Faulty.get());
    m_BrakeApplyValve2FaultyAcousticSignallingRequest.set(m_BrakeApplyValve2Faulty.get() ? eCautionSignalReq : eDeactivateSignalReq);
    m_alarm_BrakeDrainValveFaulty.set(m_BrakeDrainValveFaulty.get());
    m_BrakeDrainValveFaultyAcousticSignallingRequest.set(m_BrakeDrainValveFaulty.get() ? eCautionSignalReq : eDeactivateSignalReq);
}
void CBrakeVariant1Impl::DetermineBrakeAppliedTooLong() {
    if (m_RotorLockFeedbackSignalAvailable.get()) {
        if (m_BrakeStatus.get().BrakeState != St::Applied || m_RotorLockSystemPosition.get() == 2)  // 2 = rotor lock inserted
            Tx_BrakeApplyTime.restart();
    } else if (m_BrakeStatus.get().BrakeState != St::Applied) {
        Tx_BrakeApplyTime.restart();
    }
    if (Tx_BrakeApplyTime.value() > m_BrakeApplyMaxTime.get()) {
        m_alarm_BrakeAppliedTooLongTime.set(true);
        m_BrakeApplyTimeExceededAcousticSignallingRequest.set(eCautionSignalReq);
    } else {
        m_alarm_BrakeAppliedTooLongTime.set(false);
        m_BrakeApplyTimeExceededAcousticSignallingRequest.set(eDeactivateSignalReq);
    }
}

}}  // namespace Turbine::BrakeVariant1
