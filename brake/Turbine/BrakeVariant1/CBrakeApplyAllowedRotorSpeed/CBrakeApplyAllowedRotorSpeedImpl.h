// Hand-written logic of CBrakeApplyAllowedRotorSpeed, merged into the GENERATED skeleton by subclassing it.
// Ported from phBrakeVariant1/Source/BrakeVariant1/BrakeApplyAllowedRotorSpeed.cpp.
#pragma once
#include "Turbine/BrakeVariant1/CBrakeApplyAllowedRotorSpeed/CBrakeApplyAllowedRotorSpeed.h"

namespace Turbine { namespace BrakeVariant1 {

class CBrakeApplyAllowedRotorSpeedImpl : public CBrakeApplyAllowedRotorSpeed::CBrakeApplyAllowedRotorSpeed {
public:
    explicit CBrakeApplyAllowedRotorSpeedImpl(const halo::string& instanceName);

    /// IBrakeApplyAllowedRotorSpeed::RotorSpeedTooHigh() of the runtime: the parent reads it through a C++ call, not through a signal.
    bool RotorSpeedTooHigh() const { return m_RotorSpeedLimit.get().RotorSpeedTooHigh; }

protected:
    void onActive() override;
    void applicationStep() override;

private:
    void FilterSetup();
    void BrakeApplyRotorSpeedMaxUpdate();
    legacy::RunningMean m_generatorTachoSpeedFilter;
};

}}  // namespace Turbine::BrakeVariant1
