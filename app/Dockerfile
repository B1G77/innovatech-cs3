# HR portal image. Built and pushed by .github/workflows/ci.yml (no Docker on the admin Mac).
# Two stages: build tools stay out of the runtime image.
FROM python:3.14.10-slim-trixie AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt /tmp/requirements.txt
RUN python -m venv /venv && /venv/bin/pip install --require-virtualenv -r /tmp/requirements.txt

FROM python:3.14.10-slim-trixie
# No .pyc writes at run time: the root file system is read-only in the cluster.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/venv/bin:$PATH
COPY --from=build /venv /venv
WORKDIR /app
COPY portal ./portal
RUN python -m compileall -q /app/portal
# Numeric non-root user, so Kubernetes can check runAsNonRoot without a passwd lookup.
USER 10001:10001
EXPOSE 8000 9100
ENTRYPOINT ["python", "-m", "portal"]
