// Read-only metadata records emitted by generated components, one per ICD element.
// They carry the contract attributes of the ICD (SignalObject / ParameterObject / AlarmObject) so that
// tooling can introspect a running component and compare it with the model.
#pragma once

#include <cstddef>
#include <cstdint>

namespace icd {

enum class Direction : std::uint8_t { Input, Output };

struct SignalInfo {
    const char* name;
    const char* tag;
    Direction direction;
    const char* iecPath;
    const char* unit;
    std::uint32_t sampleRateHz;
    std::uint32_t timeoutMs;
    bool ipProtected;
    bool recordedLocally;
    const char* since;
    const char* deprecated;  // "" if not deprecated
};

struct ParameterInfo {
    const char* name;
    const char* tag;
    const char* unit;
    const char* access;
    bool persistent;
    bool auditRequired;
    bool hasRange;
    double min;
    double max;
    const char* since;
};

struct CommandInfo {
    const char* name;
    const char* internalSource;
    const char* internalPath;
    const char* roles;  // comma separated
    bool audit;
    const char* since;
};

struct AlarmInfo {
    const char* name;
    const char* uuid;
    std::uint32_t vmpGlobalId;
    const char* initialType;
    const char* ackType;
    const char* iecCategory;
    const char* shutdownType;
    const char* engineeringSystem;
    const char* since;
};

}  // namespace icd
