PYTHON ?= python3
IMAGE ?= yubi-voice-audit
INPUT ?= samples/identity_calls.jsonl

.PHONY: run test docker-run
run:
	@PYTHONPATH=src $(PYTHON) -m voice_audit "$(INPUT)"

test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

docker-run:
	docker build --tag $(IMAGE) .
	docker run --rm $(IMAGE) "$(INPUT)"
