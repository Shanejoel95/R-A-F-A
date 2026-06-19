# RAFA developer commands. `make dev` is the Phase 0 exit check.
.PHONY: help dev test lint install fmt beagle

help:
	@echo "make install   - install brain deps (editable) + dev tools"
	@echo "make dev        - run the Brain (heartbeat loop)"
	@echo "make beagle     - live beagle avatar preview in the browser"
	@echo "make logs        - print the audit-log trail (OBS-2)"
	@echo "make test       - run the test suite (pytest)"
	@echo "make lint       - ruff check"
	@echo "make fmt        - ruff format"

install:
	python3 -m pip install -e ".[dev]"

dev:
	python3 -m brain.main

# Live beagle avatar (zero install, stdlib only). Opens an SSE-driven SVG dog
# that mirrors brain/beagle.py through every pipeline state.
beagle:
	python3 -m clients.preview.server

# Audit-log viewer (OBS-2): print the transaction + event trail.
logs:
	python3 -m brain.memory.viewer

# Text console — type commands at RAFA without a mic.
# `make try` uses the offline rule resolver (no API key); T0/T1 run for real.
# `make try-cloud` uses the real Claude/Kimi router (needs ANTHROPIC_API_KEY).
try:
	python3 -m brain.cli

try-cloud:
	python3 -m brain.cli --cloud

test:
	python3 -m pytest -q

lint:
	python3 -m ruff check brain tests

fmt:
	python3 -m ruff format brain tests
