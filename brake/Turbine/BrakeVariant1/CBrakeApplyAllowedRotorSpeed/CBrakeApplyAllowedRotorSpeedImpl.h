// Hand-written logic of CBrakeApplyAllowedRotorSpeed, merged into the GENERATED skeleton by subclassing it.
// Ported from phBrakeVariant1/Source/BrakeVariant1/BrakeApplyAllowedRotorSpeed.cpp.
#pragma once
#include "Turbine/BrakeVariant1/CBrakeApplyAllowedRotorSpeed/CBrakeApplyAllowedRotorSpeed.h"

namespace Turbine { namespace BrakeVariant1 {

class CBrakeApplyAllowedRotorSpeedImpl : public CBrakeApplyAllowedRotorSpeed::CBrakeApplyAllowedRotorSpeed {
public:
    using CBrakeApplyAllowedRotorSpeed::CBrakeApplyAllowedRotorSpeed;

    /// IBrakeApplyAllowedRotorSpeed::RotorSpeedTooHigh() of the runtime: the parent reads it through a C++ call, not through a signal.
    bool RotorSpeedTooHigh() const { return m_RotorSpeedLimit.get().RotorSpeedTooHigh; }

protected:
    void applicationStep() override;

private:
    void filterSetup();
    legacy::RunningMean m_generatorTachoSpeedFilter;
    bool m_initialised = false;
    double m_cachedMeanTime = -1.0;  // the runtime reacts to a parameter change through a callback; the stand-in has none, so poll
};

}}  // namespace Turbine::BrakeVariant1
