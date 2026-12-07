PYTHON ?= $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)
export PYTHONPATH := src
DATASET ?= all
ARGS ?=

.PHONY: setup test day1 demo-synthetic fixtures verify viewer viewer-static check-links analyze demo demo-bundle screenshots deck docker-demo export stream advisor

# Creates .venv (reusing system packages), installs what the network allows, then
# installs logpulse itself so that `python -m logpulse` works inside the venv.
setup:
	python3 -m venv --system-site-packages .venv
	-.venv/bin/python -m pip install -r requirements.txt
	.venv/bin/python -m pip install --no-deps --no-build-isolation -e . || \
	  .venv/bin/python -c "import sysconfig,pathlib; pathlib.Path(sysconfig.get_paths()['purelib'],'logpulse.pth').write_text(str(pathlib.Path('src').resolve()))"
	@echo "Now run: source .venv/bin/activate"

fixtures:
	$(PYTHON) -m logpulse.synthetic tests/fixtures

test:
	$(PYTHON) -m pytest -q

day1:
	$(PYTHON) -m logpulse day1 --dataset $(DATASET) $(ARGS)

demo-synthetic:
	$(PYTHON) -m logpulse demo

verify:
	$(PYTHON) -m logpulse datasets verify

viewer:
	$(PYTHON) -m streamlit run app/app.py

viewer-static:
	$(PYTHON) app/build_static.py

# one-page HTML and PDF of the Summary section, e.g. make export DATASET=BGL
export:
	@for d in $(if $(filter all,$(DATASET)),BGL OpenStack,$(DATASET)); do $(PYTHON) app/build_static.py --summary $$d; done

check-links:
	$(PYTHON) scripts/check_links.py

analyze:
	$(PYTHON) -m logpulse analyze --dataset $(DATASET) $(ARGS)

# replay held-out data, e.g. make stream DATASET=OpenStack SPEED=10
SPEED ?= 0
stream:
	$(PYTHON) -m logpulse stream --dataset $(if $(filter all,$(DATASET)),OpenStack,$(DATASET)) --speed $(SPEED)

# ask the Advisor, e.g. make advisor DATASET=BGL Q="what should I do"
Q ?=
advisor:
	$(PYTHON) -m logpulse advisor --dataset $(if $(filter all,$(DATASET)),OpenStack,$(DATASET)) $(Q)

demo-bundle:
	$(PYTHON) scripts/make_bundle.py

# offline demo from the slim bundle (built from your outputs if it is missing)
demo:
	@[ -d demo/bundle ] || $(PYTHON) scripts/make_bundle.py
	LOGPULSE_BUNDLE=demo/bundle $(PYTHON) -m streamlit run app/app.py

screenshots:
	$(PYTHON) scripts/screenshots.py

deck:
	$(PYTHON) scripts/make_deck.py

docker-demo: demo-bundle
	docker compose up --build
