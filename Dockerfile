FROM python:3.13.18-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3

WORKDIR /app
ENV PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1
COPY src/ src/
COPY samples/ samples/
USER 10001:10001

ENTRYPOINT ["python", "-m", "voice_audit", "--policy", "all"]
CMD ["samples/policy_calls.jsonl"]
