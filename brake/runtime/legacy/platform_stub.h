// Stand-ins for the legacy platform pieces that the hand-written brake logic uses and that are NOT in this repository.
//
// In the turbine software these come from `system/dao`, `phTurbineCommon` (app.h), `filters/running_mean`, `logsys`, `SubOprCtrl`, `OperationManager`,
// `bam::ConditionMonitor` and `state` (HSM). Every behaviour below is an ASSUMPTION reconstructed from how BrakeVariant1.cpp uses it; each is marked
// `ASSUMED`. Replace this header by the real includes when building inside the turbine software. Lives next to the dao stand-in (runtime/). Force-included into every translation unit
// (`-include`) because the GENERATED headers also name these types (halo::si::*, EAcousticSignallingRequest, SubOprCtrl::COprState ...).
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <deque>
#include <functional>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "dao/component_base.h"

// ---------------------------------------------------------------- physical quantities
// ASSUMED: plain doubles in the unit of the ICD (pressure bar, time s, angular velocity rpm, flow L/min). The real halo::si types carry units;
// here a unit mix-up compiles silently - one of the issues of the hand-written route.
namespace halo { namespace si {
using angular_velocity = double;
using speed = double;
using volume_flow_rate = double;
} }

// ---------------------------------------------------------------- foreign enums (public.h / OperationManager / TurbineCommon)
namespace Turbine { enum EProdCtrlMainState { eProdCtrlMainState_Initializing, eProdCtrlMainState_Production }; }
namespace OperationManager {
enum EMainCommandType { NoneCmd, ProductionCmd };
// ASSUMED order (docs/signals.md); the real numbering is in OperationManager/public.h
enum EMainStateType { PendingInit, Emergency, PendingStop, Stopped, PendingIdle, Idle, PendingProduction, Production };
}
enum EAcousticSignallingRequest { eDeactivateSignalReq, eCautionSignalReq, eStartupSignalReq };

// ---------------------------------------------------------------- SubOprCtrl (Operation Manager sub-system control)
namespace SubOprCtrl {
enum ECmd { InitCmd, AutoCmd, ManCmd, StopCmd };
enum EState { Initialised, Auto, Manual, Stopped };
enum EServiceModeType { eServiceModeNoService, eServiceModeService, eServiceModeAutoService };
enum EPointOfOperation { ePointOfOperationRemote, ePointOfOperationLocalNacelle };

// The command object is a CLASS with queries, not an enum: the ICD maps the datatype OprCmd onto it (cpp="SubOprCtrl::COprCmd").
class COprCmd {
public:
    ECmd cmd = InitCmd;
    EServiceModeType service = eServiceModeNoService;
    EPointOfOperation point = ePointOfOperationRemote;
    bool manInTurbine = false;
    bool operator==(ECmd c) const { return cmd == c; }
    bool operator!=(ECmd c) const { return cmd != c; }
    bool IsServiceMode() const { return service == eServiceModeService; }
    bool IsAutoService() const { return service == eServiceModeAutoService; }
    bool IsManInTurbine() const { return manInTurbine; }
    EServiceModeType ActualServiceMode() const { return service; }
    EPointOfOperation ActualPointOfOperation() const { return point; }
};
struct COprState {
    EState state = Initialised;
    COprState() = default;
    COprState(EState s) : state(s) {}
    bool operator==(EState s) const { return state == s; }
};
}  // namespace SubOprCtrl

// ---------------------------------------------------------------- HydrStation interface constants
// ASSUMED values: Hydraulics::HydrStation::Interface::DontCare* are defined in HydrStationCommon.h, which is not in the repository.
namespace Hydraulics { namespace HydrStation { namespace Interface {
constexpr double DontCareMinFlow = 0.0, DontCareMaxFlow = 1.0e6, DontCareMinPress = 0.0, DontCareMaxPress = 1.0e6;
} } }

namespace legacy {

// ---------------------------------------------------------------- platform clock + timers (dao::stopwatch_timer / dao::countdown_timer)
// The platform scheduler advances the clock once per cycle BEFORE it scans the components; timers read it, components never tick them.
// ASSUMED semantics: a stopwatch accumulates only while running; reset() zeroes without changing the running flag; a countdown's timeout() is
// false until start(T).
struct Clock {
    static double& t() { static double v = 0.0; return v; }
    static double now() { return t(); }
    static void advance(double dt) { t() += dt; }
    static void reset() { t() = 0.0; }
};

class Stopwatch {
public:
    void start() { if (!m_running) { m_running = true; m_since = Clock::now(); } }
    void stop() { if (m_running) { m_acc += Clock::now() - m_since; m_running = false; } }
    void reset() { m_acc = 0.0; m_since = Clock::now(); }
    void restart() { m_acc = 0.0; m_since = Clock::now(); m_running = true; }
    double value() const { return m_acc + (m_running ? Clock::now() - m_since : 0.0); }
private:
    bool m_running = false;
    double m_acc = 0.0, m_since = 0.0;
};

class Countdown {
public:
    void start(double duration) { m_duration = duration; restart(); }
    void restart() { m_since = Clock::now(); m_running = true; }
    void stop() { m_running = false; }
    void reset() { m_since = Clock::now(); }
    bool timeout() const { return m_running && Clock::now() - m_since >= m_duration - 1e-9; }
private:
    bool m_running = false;
    double m_duration = 0.0, m_since = 0.0;
};

// ---------------------------------------------------------------- filters::RunningMeanFilter<double> (used as a sliding-window SUM)
// ASSUMED: Init(rate, period, init) keeps round(period/rate) bins (max 1000); Scan pushes a bin; Sum() is the sum of the bins in the window.
class RunningSum {
public:
    void Init(double rate, double period, double init) {
        m_n = static_cast<size_t>(std::max(1.0, std::min(1000.0, std::round(period / std::max(rate, 1e-9)))));
        Reset(init);
    }
    void Reset(double v) { m_bins.assign(m_n ? m_n : 1, v); }
    void Scan(double v) { if (m_bins.empty()) Reset(0.0); m_bins.erase(m_bins.begin()); m_bins.push_back(v); }
    double Sum() const { double s = 0; for (double b : m_bins) s += b; return s; }
private:
    size_t m_n = 1;
    std::vector<double> m_bins;
};

// filters::RunningMeanFilter<angular_velocity> as a MEAN (rotor speed filter). ASSUMED: arithmetic mean over round(period/rate) samples.
class RunningMean {
public:
    void Init(double rate, double period, double init) {
        m_n = static_cast<size_t>(std::max(1.0, std::min(1000.0, std::round(period / std::max(rate, 1e-9)))));
        m_bins.assign(m_n, init);
    }
    double Scan(double v) { if (m_bins.empty()) m_bins.assign(1, v); m_bins.erase(m_bins.begin()); m_bins.push_back(v); double s = 0; for (double b : m_bins) s += b; return s / m_bins.size(); }
private:
    size_t m_n = 1;
    std::vector<double> m_bins;
};

// ---------------------------------------------------------------- bam::ConditionMonitor
// ASSUMED (library not in the repo): Error() becomes true once the condition function has returned eError for longer than `delay`;
// eOkImmediate clears it at once; eUnchanged keeps state and timer.
enum ECondition { eError, eOkImmediate, eUnchanged };
class ConditionMonitor {
public:
    ConditionMonitor(std::function<double()> delay, std::function<ECondition()> fn) : m_delay(std::move(delay)), m_fn(std::move(fn)) {}
    void Scan(double dt) {
        switch (m_fn()) {
        case eError: m_pending = true; break;
        case eOkImmediate: m_pending = false; m_t = 0.0; m_error = false; break;
        case eUnchanged: break;
        }
        if (m_pending) { m_t += dt; if (m_t > m_delay()) m_error = true; }
    }
    bool Error() const { return m_error; }
private:
    std::function<double()> m_delay;
    std::function<ECondition()> m_fn;
    bool m_pending = false, m_error = false;
    double m_t = 0.0;
};

// ---------------------------------------------------------------- hierarchical state machine (the platform `state` objects)
// ASSUMED semantics: trans(target) exits from the active leaf upwards (including `target` itself when it is an ancestor-or-self of the active
// state: a transition to self RE-ENTERS), then enters downwards and follows the `initial` children; scan() runs the active path from the root
// downwards and stops at the first state that made a transition.
struct HState {
    const char* name;
    HState* parent = nullptr;
    HState* initial = nullptr;
    std::function<void()> entry, scan, exit;
    HState(const char* n, std::function<void()> en = {}, std::function<void()> sc = {}, std::function<void()> ex = {})
        : name(n), entry(std::move(en)), scan(std::move(sc)), exit(std::move(ex)) {}
    void substate(HState& c) { c.parent = this; }
};

class Hsm {
public:
    explicit Hsm(HState& root) : m_root(root) {}
    void start() { m_cur = nullptr; trans(m_root); }
    void trans(HState& target) {
        m_transitioned = true;
        std::vector<HState*> path;  // target up to the root
        for (HState* s = &target; s; s = s->parent) path.push_back(s);
        auto properAncestor = [&](HState* x) { return std::find(path.begin() + 1, path.end(), x) != path.end(); };
        HState* x = m_cur;
        while (x && !properAncestor(x)) { if (x->exit) x->exit(); x = x->parent; }
        // enter from below the common ancestor down to the target, then along the initial children
        size_t i = path.size();
        if (x) i = static_cast<size_t>(std::find(path.begin(), path.end(), x) - path.begin());
        for (size_t k = i; k-- > 0;) { m_cur = path[k]; if (m_cur->entry) m_cur->entry(); }
        while (m_cur->initial) { m_cur = m_cur->initial; if (m_cur->entry) m_cur->entry(); }
    }
    void scan() {
        std::vector<HState*> path;
        for (HState* s = m_cur; s; s = s->parent) path.push_back(s);
        for (size_t k = path.size(); k-- > 0;) {
            m_transitioned = false;
            if (path[k]->scan) path[k]->scan();
            if (m_transitioned) return;
        }
    }
    bool in(const HState& s) const { for (const HState* x = m_cur; x; x = x->parent) if (x == &s) return true; return false; }
private:
    HState& m_root;
    HState* m_cur = nullptr;
    bool m_transitioned = false;
};

// ---------------------------------------------------------------- logsys::operation_log
struct LogEvent { std::string tag; std::vector<std::pair<std::string, double>> args; };
}  // namespace legacy
