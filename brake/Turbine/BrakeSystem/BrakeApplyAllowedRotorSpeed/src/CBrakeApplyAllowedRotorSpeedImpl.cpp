#include "CBrakeApplyAllowedRotorSpeedImpl.h"

namespace Turbine { namespace BrakeSystem { namespace BrakeApplyAllowedRotorSpeed {

CBrakeApplyAllowedRotorSpeedImpl::CBrakeApplyAllowedRotorSpeedImpl(const halo::string& instanceName)
    : CBrakeApplyAllowedRotorSpeed(instanceName) {
    // Parameter handler(s): same lines as the runtime constructor
    m_RotorSpeedMeanTime.attach(this, &CBrakeApplyAllowedRotorSpeedImpl::FilterSetup);
    m_BrakeApplyRotorSpeedMax.attach(this, &CBrakeApplyAllowedRotorSpeedImpl::BrakeApplyRotorSpeedMaxUpdate);
}

void CBrakeApplyAllowedRotorSpeedImpl::FilterSetup() {
    const double sampleRate = kCycleMs / 1000.0;
    const double meanPeriod = std::max(m_RotorSpeedMeanTime.get(), sampleRate);  // never below the scan time (or zero)
    m_generatorTachoSpeedFilter.Init(sampleRate, meanPeriod, m_GeneratorTachoSpeed.get());
}

void CBrakeApplyAllowedRotorSpeedImpl::BrakeApplyRotorSpeedMaxUpdate() {
    m_RotorSpeedLimit.edit().BrakeApplyRotorSpeedMax = m_BrakeApplyRotorSpeedMax.get();
}

void CBrakeApplyAllowedRotorSpeedImpl::onActive() {  // the handlers also run for the initial parameter values
    FilterSetup();
    BrakeApplyRotorSpeedMaxUpdate();
}

void CBrakeApplyAllowedRotorSpeedImpl::applicationStep() {
    RotorSpeedLimit& out = m_RotorSpeedLimit.edit();
    // GearRatio is 0.0 until the integrator sets it (a per-turbine-type PMX value): the division yields inf, as in the runtime
    out.FilteredRotorSpeed = m_generatorTachoSpeedFilter.Scan(m_GeneratorTachoSpeed.get()) / m_GearRatio.get();
    out.RotorSpeedTooHigh = out.FilteredRotorSpeed > m_BrakeApplyRotorSpeedMax.get();
}

}}}  // namespace Turbine::BrakeSystem::BrakeApplyAllowedRotorSpeed
