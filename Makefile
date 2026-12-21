PYTHON ?= python3

.PHONY: native backlog test-native test lint ci ci-python ci-native

native:
	mkdir -p bin
	cd native && go build -trimpath -o ../bin/mgwiki-scan ./cmd/mgwiki-scan

backlog:
	mkdir -p bin
	cd native && go build -trimpath -o ../bin/mgwiki-backlog ./cmd/mgwiki-backlog

test-native:
	cd native && go vet ./... && go test ./...

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check mgwiki_editor tests
	$(PYTHON) -m ruff format --check mgwiki_editor tests

ci: ci-python ci-native

ci-python: lint native test

# Build first so the wrapper tests exercise the scanner instead of skipping it.
test: native

ci-native: native test-native
	$(PYTHON) -m pytest tests/test_native.py
