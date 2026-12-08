PYTHON ?= python3

.PHONY: test test-js test-all validate icons build run demo clean

test:
	$(MAKE) -C dev test

test-js:
	$(MAKE) -C dev test-js

test-all:
	$(MAKE) -C dev test-all

validate:
	$(PYTHON) dev/scripts/validate_source.py

icons:
	$(MAKE) -C dev icons

build:
	$(MAKE) -C dev build

run:
	$(MAKE) -C dev run

demo:
	$(MAKE) -C dev demo

clean:
	$(MAKE) -C dev clean
