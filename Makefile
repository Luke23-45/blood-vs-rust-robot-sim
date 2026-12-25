# One entry point for every common task. Run `make help` first.
#
# Toolchain pins: Blood in .blood-version, Rust in rust-toolchain.toml.
# `make check-versions` enforces them; build depends on it.
# BLOOD_CPU=native builds for this machine; Rust and C++ use the matching
# native flags. Rust overflow checks stay on because Blood release builds
# keep them (see METHODOLOGY.md).

BLOOD ?= blood
RUSTC ?= rustc
CXX ?= g++
PYTHON ?= python3
BUILD := build
# Each benchmark run writes its own dated receipt; history is never
# overwritten. Override with RECEIPT=path to regenerate a specific one.
RECEIPT ?= results/$(shell date -u +%F)/receipt.json

RUSTFLAGS ?= -C opt-level=3 -C overflow-checks=yes -C target-cpu=native
CXXFLAGS ?= -O3 -march=native -std=c++17 -Wall -Wextra

BINARIES := $(BUILD)/robot-blood-naive $(BUILD)/robot-blood-optimized \
	$(BUILD)/robot-rust-naive $(BUILD)/robot-rust-optimized $(BUILD)/robot-cpp

.DELETE_ON_ERROR:
.PHONY: help check-versions build verify test bench chart reproduce clean
help:
	@echo "make build      check toolchain pins, build five binaries into build/"
	@echo "make verify     parity gate: identical output from every binary"
	@echo "make test       unit tests (Blood, Rust) + parity gate"
	@echo "make bench      benchmark, write $(RECEIPT)"
	@echo "make chart      regenerate results/chart.png from $(RECEIPT)"
	@echo "make reproduce  test + bench + chart, end to end"
	@echo "make clean      remove build/"

check-versions:
	@blood_ver="$$($(BLOOD) --version)"; pin="$$(cat .blood-version)"; \
	case "$$blood_ver" in *"$$pin"*) ;; \
	*) echo "error: blood is '$$blood_ver', .blood-version pins $$pin"; exit 1;; esac
	@rust_ver="$$($(RUSTC) --version)"; \
	pin="$$(sed -n 's/.*channel = "\(.*\)"/\1/p' rust-toolchain.toml)"; \
	case "$$rust_ver" in *"$$pin"*) ;; \
	*) echo "error: rustc is '$$rust_ver', rust-toolchain.toml pins $$pin"; exit 1;; esac
	@echo "toolchain pins ok: $$($(BLOOD) --version), $$($(RUSTC) --version)"

build: check-versions $(BINARIES)

$(BUILD)/.stamp:
	mkdir -p $(BUILD)
	touch $@

$(BUILD)/robot-blood-naive: implementations/blood-naive/main.blood \
		implementations/blood-naive/package.blood Makefile | $(BUILD)/.stamp
	cd implementations/blood-naive && BLOOD_CPU=native $(BLOOD) build --release --opt 3 -o ../../$@

$(BUILD)/robot-blood-optimized: implementations/blood-optimized/main.blood \
		implementations/blood-optimized/package.blood Makefile | $(BUILD)/.stamp
	cd implementations/blood-optimized && BLOOD_CPU=native $(BLOOD) build --release --opt 3 -o ../../$@

$(BUILD)/robot-rust-naive: implementations/rust-naive/main.rs Makefile | $(BUILD)/.stamp
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(BUILD)/robot-rust-optimized: implementations/rust-optimized/main.rs Makefile | $(BUILD)/.stamp
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(BUILD)/robot-cpp: implementations/cpp/main.cpp Makefile | $(BUILD)/.stamp
	$(CXX) $(CXXFLAGS) -o $@ $< -lm

verify: build
	$(PYTHON) harness/verify.py

test: build
	cd implementations/blood-naive && $(BLOOD) test && $(BLOOD) lint
	cd implementations/blood-optimized && $(BLOOD) test && $(BLOOD) lint
	$(RUSTC) --test -o $(BUILD)/rust-naive-test implementations/rust-naive/main.rs && $(BUILD)/rust-naive-test
	$(RUSTC) --test -o $(BUILD)/rust-optimized-test implementations/rust-optimized/main.rs && $(BUILD)/rust-optimized-test
	$(PYTHON) -m py_compile harness/common.py harness/verify.py harness/bench.py harness/chart.py
	$(PYTHON) harness/verify.py

bench: build
	$(PYTHON) harness/bench.py --out $(RECEIPT)

chart:
	$(PYTHON) harness/chart.py $(RECEIPT) --out results/chart.png

reproduce: test bench chart

clean:
	rm -rf $(BUILD)
