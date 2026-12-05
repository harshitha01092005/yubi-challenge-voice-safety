PYTHON ?= python3
IMAGE ?= yubi-voice-audit

.PHONY: run test docker-run
run:
	@PYTHONPATH=src $(PYTHON) -m voice_audit samples/identity_calls.jsonl

test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

docker-run:
	docker build --tag $(IMAGE) .
	docker run --rm $(IMAGE)
