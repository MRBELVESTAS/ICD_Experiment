#!/bin/sh
# Build the GENERATED skeleton + the HAND-WRITTEN logic (src/) into one executable.  Usage: ./build.sh <main.cpp> <out>
set -e
cd "$(dirname "$0")"
${CXX:-g++} -std=c++17 -Wall -Wextra -Wpedantic -Werror -include src/platform_stub.h -Iruntime -I. -Isrc "$1" src/*.cpp \
  Turbine/BrakeVariant1/CBrakeVariant1/CBrakeVariant1.cpp Turbine/BrakeVariant1/CBrakeApplyAllowedRotorSpeed/CBrakeApplyAllowedRotorSpeed.cpp -o "$2"
