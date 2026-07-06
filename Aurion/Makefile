.PHONY: ci lint test botlane

ci:
	python scripts/ci_quick.py

lint:
	python -m ruff check .
	python -m ruff format --check .

test:
	python -m pytest

botlane:
	python -m tools.bot_lane_run --mode check --ticks 120 --seed 1 --skip-pytest
