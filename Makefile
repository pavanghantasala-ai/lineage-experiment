PY ?= .venv/bin/python

setup:
	python3 -m venv .venv && $(PY) -m pip install -r requirements.txt

test:
	$(PY) -m pytest -q

scenarios:
	$(PY) -m lab.scenarios

reproduce:
	$(PY) -m lab.cli all
