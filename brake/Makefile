# Targets assume the SWIM virtualenv (ckdl + jinja2). Override PY / CXX as needed, e.g.
#   make test CXX="python -m ziglang c++"
PY  ?= /home/mrbel/software-interface-management/model/.venv/bin/python
CXX ?= c++
ICD  = $(PY) tools/icd.py

.PHONY: all validate gen check test export snapshot evidence build scenarios

all: validate gen check test

validate:
	$(ICD) validate

gen:
	$(ICD) gen

check: validate
	$(ICD) gen --check
	$(ICD) check

# tool tests (tools/tests, include the build and run of the component scenarios)
test:
	CXX="$(CXX)" $(PY) -m unittest discover -s tools/tests

export:
	$(ICD) export --out exports
	cd /home/mrbel/software-interface-management/model && .venv/bin/python -m swim.cli.incubator $(CURDIR)/exports/attach.jsonl > $(CURDIR)/exports/idl.kdl

# Freeze the current interface versions into <node>/model/releases/ (refuses to overwrite a different contract)
snapshot:
	$(ICD) snapshot

# Refresh the runtime evidence (analysis/data/runtime_evidence.json) from currentRepo/. analysis/build_icd.py and extend_icd.py, which
# bootstrapped the first model, write the pre-BrakeSystem layout and would overwrite the hand-maintained model: they refuse to run
# unless ICD_REBUILD_DRAFT=1 is set.
evidence:
	python3 analysis/extract_runtime.py

# GENERATED skeleton (<component>/gen/) + HAND-WRITTEN logic (<component>/src/) -> one executable; then the component scenario tests
build:
	mkdir -p build && ./build.sh Turbine/BrakeSystem/BrakeVariant1/tests/manual_scenarios.cpp build/scenarios

scenarios: build
	./build/scenarios
