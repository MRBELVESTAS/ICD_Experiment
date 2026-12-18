#!/bin/sh
# Build the GENERATED skeleton (<component>/gen/) + the HAND-WRITTEN logic (<component>/src/) into one executable with the component tests.
# Usage: ./build.sh <main.cpp> <out>      (default main: Turbine/BrakeSystem/BrakeVariant1/tests/manual_scenarios.cpp)
set -e
cd "$(dirname "$0")"
V=Turbine/BrakeSystem/BrakeVariant1
R=Turbine/BrakeSystem/BrakeApplyAllowedRotorSpeed
${CXX:-g++} -std=c++17 -Wall -Wextra -Wpedantic -Werror -include runtime/legacy/platform_stub.h -Iruntime -I. "${1:-$V/tests/manual_scenarios.cpp}" \
  $V/gen/CBrakeVariant1.cpp $V/src/CBrakeVariant1Impl.cpp \
  $R/gen/CBrakeApplyAllowedRotorSpeed.cpp $R/src/CBrakeApplyAllowedRotorSpeedImpl.cpp -o "${2:-build/scenarios}"
