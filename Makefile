PYTHON ?= $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)
export PYTHONPATH := src
DATASET ?= all
ARGS ?=

.PHONY: setup test day1 demo-synthetic fixtures verify viewer viewer-static check-links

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
	$(PYTHON) -m streamlit run app/day1_viewer.py

viewer-static:
	$(PYTHON) app/build_static.py

check-links:
	$(PYTHON) scripts/check_links.py
