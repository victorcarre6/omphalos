.PHONY: test tnr tnr-refs screenshots

TEST_BUDGET ?= 1  # secondes : 2 × médiane de 5 runs (0,336 s, mesure du 05:12)

test:  ## tests/tdd/, rapides et mockés, sous budget
	timeout $(TEST_BUDGET) python -m unittest discover -s tests/tdd -t .

tnr:  ## tests/tnr/ sur data/tnr/ contre les références gelées
	python -m unittest discover -s tests/tnr -t .

tnr-refs:  ## régénère data/tnr/units.json et references.json (manuel, jamais pour faire passer un changement)
	python data/tnr/generate.py
	python data/tnr/run.py --freeze

PLAYWRIGHT_PYTHON ?= $(error PLAYWRIGHT_PYTHON absent : chemin du python du venv Playwright)

screenshots:  ## docs/screenshots/ : 5 vues x 2 thèmes sur backend factice (fixtures, aucun réseau)
	npm run build
	$(PLAYWRIGHT_PYTHON) scripts/screenshots.py
