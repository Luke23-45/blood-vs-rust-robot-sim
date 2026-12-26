# One entry point for every common task. Run `make help` first.
#
# Toolchain pins: Blood in .blood-version, Rust in rust-toolchain.toml.
# `make check-versions` enforces them; build depends on it.
# BLOOD_CPU=native builds for this machine; Rust and C++ use the matching
# native flags. Rust overflow checks stay on because Blood release builds
# keep them. C++ FP contraction is off so FMA fusion does not give C++ an
# advantage Rust and Blood do not get (see METHODOLOGY.md).

BLOOD ?= blood
RUSTC ?= rustc
CXX ?= g++
PYTHON ?= python3
BUILD := build
# Each benchmark run writes a timestamped receipt; history is never
# overwritten. Override with RECEIPT=path for a specific file.
STAMP := $(shell date -u +%Y-%m-%dT%H%M%SZ)
RECEIPT ?= results/$(shell date -u +%F)/receipt-$(STAMP).json
TRIG_RECEIPT ?= results/$(shell date -u +%F)/trig-receipt-$(STAMP).json
CONTROL_RECEIPT ?= results/$(shell date -u +%F)/control-receipt-$(STAMP).json
CHAIN_RECEIPT ?= results/$(shell date -u +%F)/chain-receipt-$(STAMP).json
AA_RECEIPT ?= results/$(shell date -u +%F)/aa-receipt-$(STAMP).json
SCALING_RECEIPT ?= results/$(shell date -u +%F)/scaling-receipt-$(STAMP).json

RUSTFLAGS ?= -C opt-level=3 -C overflow-checks=yes -C target-cpu=native
CXXFLAGS ?= -O3 -march=native -std=c++17 -Wall -Wextra -ffp-contract=off
export RUSTFLAGS_USED := rustc $(RUSTFLAGS)
export CXXFLAGS_USED := $(CXX) $(CXXFLAGS)
export BLOOD_FLAGS := BLOOD_CPU=native blood build --release --opt 3

ROBOT_BINARIES := $(BUILD)/robot-blood-naive $(BUILD)/robot-blood-optimized \
	$(BUILD)/robot-rust-naive $(BUILD)/robot-rust-optimized \
	$(BUILD)/robot-cpp-naive $(BUILD)/robot-cpp-optimized
ABLATION_BINARIES := $(BUILD)/trig-blood $(BUILD)/trig-rust $(BUILD)/trig-cpp \
	$(BUILD)/control-blood $(BUILD)/control-rust \
	$(BUILD)/chain-blood $(BUILD)/chain-rust $(BUILD)/chain-cpp
BINARIES := $(ROBOT_BINARIES) $(ABLATION_BINARIES)

.DELETE_ON_ERROR:
.PHONY: help check-versions build verify fuzz test bench bench-trig \
	bench-control bench-chain bench-aa scaling chart animate video reproduce clean
help:
	@echo "make build         check pins, build all binaries into build/"
	@echo "make verify        parity gate: identical output and CLI behaviour"
	@echo "make fuzz          random-size parity across implementations"
	@echo "make test          unit tests + parity gate + fuzz"
	@echo "make bench         robot benchmark, timestamped receipt"
	@echo "make bench-trig    trig microbenchmark (ablation)"
	@echo "make bench-control trig-free control simulation (ablation)"
	@echo "make bench-chain   dependent-chain trig latency (ablation)"
	@echo "make bench-aa      A/A noise control (Rust vs itself)"
	@echo "make scaling       ratio stability across workload sizes"
	@echo "make chart         chart from the latest robot receipt"
	@echo "make animate       robot-arm animation from simulated trajectory"
	@echo "make video         12s benchmark story video"
	@echo "make reproduce     test + bench + chart, end to end"
	@echo "make clean         remove build/"

check-versions:
	@blood_ver="$$($(BLOOD) --version)"; pin="$$(cat .blood-version)"; \
	echo "$$blood_ver" | grep -Eq "^blood $$pin( |$$)" || \
	{ echo "error: blood is '$$blood_ver', .blood-version pins $$pin"; exit 1; }
	@rust_ver="$$($(RUSTC) --version)"; \
	pin="$$(sed -n 's/.*channel = "\(.*\)"/\1/p' rust-toolchain.toml)"; \
	echo "$$rust_ver" | grep -Eq "^rustc $$pin( |$$)" || \
	{ echo "error: rustc is '$$rust_ver', rust-toolchain.toml pins $$pin"; exit 1; }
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

$(BUILD)/trig-blood: implementations/trig-blood/main.blood \
		implementations/trig-blood/package.blood Makefile | $(BUILD)/.stamp
	cd implementations/trig-blood && BLOOD_CPU=native $(BLOOD) build --release --opt 3 -o ../../$@

$(BUILD)/control-blood: implementations/control-blood/main.blood \
		implementations/control-blood/package.blood Makefile | $(BUILD)/.stamp
	cd implementations/control-blood && BLOOD_CPU=native $(BLOOD) build --release --opt 3 -o ../../$@

$(BUILD)/robot-rust-naive: implementations/rust-naive/main.rs Makefile | $(BUILD)/.stamp
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(BUILD)/robot-rust-optimized: implementations/rust-optimized/main.rs Makefile | $(BUILD)/.stamp
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(BUILD)/trig-rust: implementations/trig-rust/main.rs Makefile | $(BUILD)/.stamp
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(BUILD)/control-rust: implementations/control-rust/main.rs Makefile | $(BUILD)/.stamp
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(BUILD)/chain-blood: implementations/chain-blood/main.blood \
		implementations/chain-blood/package.blood Makefile | $(BUILD)/.stamp
	cd implementations/chain-blood && BLOOD_CPU=native $(BLOOD) build --release --opt 3 -o ../../$@

$(BUILD)/chain-rust: implementations/chain-rust/main.rs Makefile | $(BUILD)/.stamp
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

$(BUILD)/chain-cpp: implementations/chain-cpp/main.cpp Makefile | $(BUILD)/.stamp
	$(CXX) $(CXXFLAGS) -o $@ $< -lm

$(BUILD)/robot-cpp-naive: implementations/cpp-naive/main.cpp Makefile | $(BUILD)/.stamp
	$(CXX) $(CXXFLAGS) -o $@ $< -lm

$(BUILD)/robot-cpp-optimized: implementations/cpp-optimized/main.cpp Makefile | $(BUILD)/.stamp
	$(CXX) $(CXXFLAGS) -o $@ $< -lm

$(BUILD)/trig-cpp: implementations/trig-cpp/main.cpp Makefile | $(BUILD)/.stamp
	$(CXX) $(CXXFLAGS) -o $@ $< -lm

verify: build
	$(PYTHON) harness/verify.py

fuzz: build
	$(PYTHON) harness/fuzz_parity.py

test: build
	cd implementations/blood-naive && $(BLOOD) test && $(BLOOD) lint
	cd implementations/blood-optimized && $(BLOOD) test && $(BLOOD) lint
	cd implementations/trig-blood && $(BLOOD) test && $(BLOOD) lint
	cd implementations/control-blood && $(BLOOD) test && $(BLOOD) lint
	cd implementations/chain-blood && $(BLOOD) test && $(BLOOD) lint
	$(RUSTC) --test -o $(BUILD)/rust-naive-test implementations/rust-naive/main.rs && $(BUILD)/rust-naive-test
	$(RUSTC) --test -o $(BUILD)/rust-optimized-test implementations/rust-optimized/main.rs && $(BUILD)/rust-optimized-test
	$(RUSTC) --test -o $(BUILD)/trig-rust-test implementations/trig-rust/main.rs && $(BUILD)/trig-rust-test
	$(RUSTC) --test -o $(BUILD)/control-rust-test implementations/control-rust/main.rs && $(BUILD)/control-rust-test
	$(RUSTC) --test -o $(BUILD)/chain-rust-test implementations/chain-rust/main.rs && $(BUILD)/chain-rust-test
	$(PYTHON) -m py_compile harness/common.py harness/verify.py harness/bench.py harness/chart.py harness/fuzz_parity.py harness/animate.py harness/scaling.py harness/video.py
	$(PYTHON) harness/verify.py
	$(PYTHON) harness/fuzz_parity.py

bench: build
	$(PYTHON) harness/bench.py --suite robot --out $(RECEIPT)

bench-trig: build
	$(PYTHON) harness/bench.py --suite trig --out $(TRIG_RECEIPT)

bench-control: build
	$(PYTHON) harness/bench.py --suite control --out $(CONTROL_RECEIPT)

bench-chain: build
	$(PYTHON) harness/bench.py --suite chain --out $(CHAIN_RECEIPT)

bench-aa: build
	$(PYTHON) harness/bench.py --suite robot --aa --out $(AA_RECEIPT)

scaling: build
	$(PYTHON) harness/scaling.py --out $(SCALING_RECEIPT)

chart:
	@latest="$$(ls -t results/*/receipt-*.json 2>/dev/null | head -1)"; \
	if [ -z "$$latest" ]; then echo "no robot receipt found; run make bench"; exit 1; fi; \
	echo "charting $$latest"; \
	$(PYTHON) harness/chart.py "$$latest" --out assets/benchmark-chart.png

animate: build
	$(PYTHON) harness/animate.py

video: build
	$(PYTHON) harness/video.py

reproduce: test bench chart

clean:
	rm -rf $(BUILD)
