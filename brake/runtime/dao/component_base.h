// Minimal stand-in for the platform `dao` framework (system/dao/include/dao/component_base.h).
//
// It reproduces only what generated components use, with the same attach() signatures that the
// attach parser recognises (see software-interface-management/model/swim/io/attach_json/signatures.kdl),
// so the generated code compiles and runs stand-alone. Replace this directory with the real
// framework headers to build inside the turbine software; the generated sources do not change,
// except that halo::si quantity literals may need explicit unit construction there.
#pragma once

#include <cstdint>
#include <functional>
#include <initializer_list>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

namespace halo {
using string = std::string;
namespace si {
using pressure = double;
using temperature = double;
using time = double;
}  // namespace si
}  // namespace halo

namespace dao {

/// Caller identity of a command, as established by the security layer.
class session {
public:
    session(std::initializer_list<const char*> roles = {}) {
        for (const char* r : roles) m_roles.insert(r);
    }
    bool has_any_role(const char* csv) const {
        std::stringstream ss(csv);
        std::string role;
        while (std::getline(ss, role, ',')) {
            if (m_roles.count(role)) return true;
        }
        return false;
    }

private:
    std::set<std::string> m_roles;
};

/// Name-based wiring: an output publishes to every input attached with the same tag.
class bus {
public:
    static bus& instance() {
        static bus b;
        return b;
    }
    void reset() { *this = bus(); }

    void add_input(const std::string& tag, std::function<void(const void*)> sink) { m_inputs[tag].push_back(std::move(sink)); }
    void publish(const std::string& tag, const void* value) {
        for (auto& sink : m_inputs[tag]) sink(value);
    }
    void add_parameter(const std::string& tag, std::function<void(const void*)> setter) { m_params[tag] = std::move(setter); }
    template <class T>
    bool write_parameter(const std::string& tag, const T& v) {
        auto it = m_params.find(tag);
        if (it == m_params.end()) return false;
        it->second(&v);
        return true;
    }
    void add_alarm(const std::string& name, const bool* state) { m_alarms[name] = state; }
    bool alarm_active(const std::string& name) const {
        auto it = m_alarms.find(name);
        return it != m_alarms.end() && *it->second;
    }
    void add_command(const std::string& name, const std::string& source) { m_commands[name] = source; }
    bool has_command(const std::string& name) const { return m_commands.count(name) != 0; }

private:
    std::map<std::string, std::vector<std::function<void(const void*)>>> m_inputs;
    std::map<std::string, std::function<void(const void*)>> m_params;
    std::map<std::string, const bool*> m_alarms;
    std::map<std::string, std::string> m_commands;
};

class input_base {
public:
    virtual ~input_base() = default;
    virtual void bind(const char* tag) = 0;
};
class output_base {
public:
    virtual ~output_base() = default;
    virtual void bind(const char* tag) = 0;
};
class parameter_base {
public:
    virtual ~parameter_base() = default;
    virtual void bind(const char* tag) = 0;
};
class alarm_base {
public:
    virtual ~alarm_base() = default;
    virtual void bind(const char* name) = 0;
};

template <class T>
class input : public input_base {
public:
    void bind(const char* tag) override {
        bus::instance().add_input(tag, [this](const void* v) { m_value = *static_cast<const T*>(v); });
    }
    const T& get() const { return m_value; }

private:
    T m_value{};
};

template <class T>
class output : public output_base {
public:
    void bind(const char* tag) override { m_tag = tag; }
    void set(const T& v) {
        m_value = v;
        publish();
    }
    /// Modify the value in place (used to drive one member of a signal-group); published once per cycle by step().
    T& edit() { return m_value; }
    void publish() {
        if (!m_tag.empty()) bus::instance().publish(m_tag, &m_value);
    }
    const T& get() const { return m_value; }

private:
    T m_value{};
    std::string m_tag;
};

template <class T>
class parameter : public parameter_base {
public:
    explicit parameter(T def = T{}) : m_value(def) {}
    void bind(const char* tag) override {
        bus::instance().add_parameter(tag, [this](const void* v) {
            m_value = *static_cast<const T*>(v);
            for (auto& cb : m_onChange) cb();
        });
    }
    const T& get() const { return m_value; }

    /// Change handler, same call shape as the platform: `Px_X.attach(this, &Component::Handler)`. Fired whenever a new value is written.
    template <class Owner>
    void attach(Owner* owner, void (Owner::*handler)()) {
        m_onChange.push_back([owner, handler] { (owner->*handler)(); });
    }

private:
    T m_value;
    std::vector<std::function<void()>> m_onChange;
};

class alarm : public alarm_base {
public:
    void bind(const char* name) override { bus::instance().add_alarm(name, &m_active); }
    void set(bool active) { m_active = active; }
    bool active() const { return m_active; }

private:
    bool m_active = false;
};

class component_base {
public:
    explicit component_base(const halo::string& name) : m_name(name) {}
    virtual ~component_base() = default;
    const halo::string& name() const { return m_name; }

    void attach(input_base& p, const char* tag) { p.bind(tag); }
    void attach(output_base& p, const char* tag) { p.bind(tag); }
    void attach(parameter_base& p, const char* tag) { p.bind(tag); }
    void attach(alarm_base& p, const char* name) { p.bind(name); }
    void register_command(const char* name, const char* source) { bus::instance().add_command(name, source); }

private:
    halo::string m_name;
};

}  // namespace dao
