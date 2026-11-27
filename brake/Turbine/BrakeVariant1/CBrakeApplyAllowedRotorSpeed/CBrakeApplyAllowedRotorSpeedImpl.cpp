#include "CBrakeApplyAllowedRotorSpeedImpl.h"

namespace Turbine { namespace BrakeVariant1 {

void CBrakeApplyAllowedRotorSpeedImpl::filterSetup() {
    const double sampleRate = kCycleMs / 1000.0;
    const double meanPeriod = std::max(m_RotorSpeedMeanTime.get(), sampleRate);  // never below the scan time (or zero)
    m_generatorTachoSpeedFilter.Init(sampleRate, meanPeriod, m_GeneratorTachoSpeed.get());
    m_cachedMeanTime = m_RotorSpeedMeanTime.get();
}

void CBrakeApplyAllowedRotorSpeedImpl::applicationStep() {
    if (!m_initialised || m_cachedMeanTime != m_RotorSpeedMeanTime.get()) {  // Px_RotorSpeedMeanTime.attach(this, &FilterSetup)
        filterSetup();
        m_initialised = true;
    }
    RotorSpeedLimit& out = m_RotorSpeedLimit.edit();
    out.BrakeApplyRotorSpeedMax = m_BrakeApplyRotorSpeedMax.get();  // BrakeApplyRotorSpeedMaxUpdate() (callback in the runtime)
    // GearRatio is 0.0 until the integrator sets it (it is a per-turbine-type PMX value): the division yields inf, as in the runtime
    out.FilteredRotorSpeed = m_generatorTachoSpeedFilter.Scan(m_GeneratorTachoSpeed.get()) / m_GearRatio.get();
    out.RotorSpeedTooHigh = out.FilteredRotorSpeed > m_BrakeApplyRotorSpeedMax.get();
}

}}  // namespace Turbine::BrakeVariant1
