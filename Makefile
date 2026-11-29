PYTHON ?= python3
.PHONY: all crawl aux qpr build verify serve publish clean

all: crawl aux build

crawl:
	$(PYTHON) pipeline/crawl.py

aux:
	$(PYTHON) pipeline/fetch_aux.py

qpr:
	$(PYTHON) pipeline/fetch_qpr.py

build:
	$(PYTHON) pipeline/build.py

verify:
	$(PYTHON) pipeline/verify.py

serve: build
	cd site && $(PYTHON) -m http.server 8777

publish: verify
	./scripts/publish.sh

clean:
	rm -rf raw raw_qpr site/data
