PYTHON ?= python3
IMAGE ?= yubi-voice-audit
INPUT ?= samples/policy_calls.jsonl

.PHONY: run test docker-run benchmark evaluate
run:
	@PYTHONPATH=src $(PYTHON) -m voice_audit --policy all "$(INPUT)"

test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

benchmark:
	@PYTHONPATH=src $(PYTHON) benchmarks/run.py $(BENCH_ARGS)

evaluate:
	@PYTHONPATH=src $(PYTHON) benchmarks/evaluate.py $(EVAL_ARGS)

docker-run:
	@docker build --tag $(IMAGE) . >&2
	@docker run --rm $(IMAGE) "$(INPUT)"
