# Targets assume the SWIM virtualenv (ckdl + jinja2). Override PY / CXX as needed, e.g.
#   make test CXX="python -m ziglang c++"
PY  ?= /home/mrbel/software-interface-management/model/.venv/bin/python
CXX ?= c++
ICD  = $(PY) tools/icd.py

.PHONY: all validate gen check test cpp-test export snapshot

all: validate gen check test

validate:
	$(ICD) validate

gen:
	$(ICD) gen

check: validate
	$(ICD) gen --check
	$(ICD) check

test: cpp-test
	$(PY) -m unittest discover -s tests

cpp-test:
	CXX="$(CXX)" tests/run_cpp_tests.sh

export:
	$(ICD) export --out exports
	cd /home/mrbel/software-interface-management/model && .venv/bin/python -m swim.cli.incubator $(CURDIR)/exports/attach.jsonl > $(CURDIR)/exports/idl.kdl

# Freeze the current interface versions as release baselines (refuses to overwrite a different contract)
snapshot:
	$(ICD) snapshot
