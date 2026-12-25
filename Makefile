# One entry point for every common task. Run `make help` first.
#
# Toolchain pins: Blood in .blood-version, Rust in rust-toolchain.toml.
# BLOOD_CPU=native builds for this machine; Rust and C++ use the matching
# native flags. Rust overflow checks stay on because Blood release builds
# keep them (see METHODOLOGY.md).

BLOOD ?= blood
RUSTC ?= rustc
CXX ?= g++
PYTHON ?= python3
BUILD := build
RECEIPT := results/2026-12-25/receipt.json

RUSTFLAGS := -C opt-level=3 -C overflow-checks=yes -C target-cpu=native
CXXFLAGS := -O3 -march=native

BINARIES := $(BUILD)/robot-blood-naive $(BUILD)/robot-blood-optimized \
	$(BUILD)/robot-rust-naive $(BUILD)/robot-rust-optimized $(BUILD)/robot-cpp

.PHONY: help build verify test bench chart reproduce clean
help:
	@echo "make build      build all five implementations into build/"
	@echo "make verify     parity gate: identical output from every binary"
	@echo "make test       unit tests (Blood, Rust) + parity gate"
	@echo "make bench      benchmark, write $(RECEIPT)"
	@echo "make chart      regenerate results/chart.png from the receipt"
	@echo "make reproduce  build + verify + bench + chart, end to end"
	@echo "make clean      remove build/"

build: $(BINARIES)

$(BUILD)/.stamp:
	mkdir -p $(BUILD)
	touch $@

$(BUILD)/robot-blood-naive: implementations/blood-naive/main.blood | $(BUILD)/.stamp
	cd implementations/blood-naive && BLOOD_CPU=native $(BLOOD) build --release --opt 3 -o ../../$@

$(BUILD)/robot-blood-optimized: implementations/blood-optimized/main.blood | $(BUILD)/.stamp
	cd implementations/blood-optimized && BLOOD_CPU=native $(BLOOD) build --release --opt 3 -o ../../$@

$(BUILD)/robot-rust-naive: implementations/rust-naive/main.rs | $(BUILD)/.stamp
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(BUILD)/robot-rust-optimized: implementations/rust-optimized/main.rs | $(BUILD)/.stamp
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(BUILD)/robot-cpp: implementations/cpp/main.cpp | $(BUILD)/.stamp
	$(CXX) $(CXXFLAGS) -o $@ $< -lm

verify: build
	$(PYTHON) harness/verify.py

test: build
	cd implementations/blood-naive && $(BLOOD) test && $(BLOOD) lint
	cd implementations/blood-optimized && $(BLOOD) test && $(BLOOD) lint
	$(RUSTC) --test -o $(BUILD)/rust-naive-test implementations/rust-naive/main.rs && $(BUILD)/rust-naive-test
	$(RUSTC) --test -o $(BUILD)/rust-optimized-test implementations/rust-optimized/main.rs && $(BUILD)/rust-optimized-test
	$(PYTHON) harness/verify.py

bench: build
	$(PYTHON) harness/bench.py --out $(RECEIPT)

chart:
	$(PYTHON) harness/chart.py $(RECEIPT) --out results/chart.png

reproduce: test bench chart

clean:
	rm -rf $(BUILD)
