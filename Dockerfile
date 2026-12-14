# The nodes run Python 3.9, and the code supports both forms of installation.
FROM python:3.9-slim

# perf, pmc (linuxptp), ip (iproute2), pgrep (procps)
RUN apt-get update \
 && apt-get install -y --no-install-recommends linux-perf linuxptp iproute2 procps \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/agent
COPY agent/ ./agent/

# docker build --build-arg VERSION=$(git rev-parse --short HEAD) ...
ARG VERSION
RUN test -n "$VERSION" && echo "$VERSION" > agent/VERSION \
 && python3 -m compileall -q agent

ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python3", "-m", "agent.main"]
CMD ["serve"]
