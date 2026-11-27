#!/bin/sh
# Build the GENERATED skeleton + the HAND-WRITTEN logic that sits next to it (Turbine/<node>/<component>/C*Impl.*) into one executable.
# Usage: ./build.sh <main.cpp> <out>
set -e
cd "$(dirname "$0")"
D=Turbine/BrakeVariant1
${CXX:-g++} -std=c++17 -Wall -Wextra -Wpedantic -Werror -include runtime/legacy/platform_stub.h -Iruntime -I. "$1" \
  $D/CBrakeVariant1/CBrakeVariant1.cpp $D/CBrakeVariant1/CBrakeVariant1Impl.cpp \
  $D/CBrakeApplyAllowedRotorSpeed/CBrakeApplyAllowedRotorSpeed.cpp $D/CBrakeApplyAllowedRotorSpeed/CBrakeApplyAllowedRotorSpeedImpl.cpp -o "$2"
