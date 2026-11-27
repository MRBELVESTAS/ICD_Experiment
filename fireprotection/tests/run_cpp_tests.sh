#!/usr/bin/env bash
# Compile the generated components with warnings as errors and run the smoke test.
# CXX can be any C++17 compiler, e.g. CXX="python -m ziglang c++" when no system compiler is installed.
set -euo pipefail
cd "$(dirname "$0")/.."
CXX=${CXX:-c++}
OUT=${OUT:-/tmp/icd_smoke}
SOURCES=$(find Turbine -name 'C*.cpp' | sort)
# shellcheck disable=SC2086
$CXX -std=c++17 -Wall -Wextra -Wpedantic -Werror -I runtime -I . tests/smoke_test.cpp $SOURCES -o "$OUT"
"$OUT"
