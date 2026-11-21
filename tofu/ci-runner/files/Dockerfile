# The job image of ci-runner-1: a small copy of the tools that the Platform
# CI lanes take from GitHub's Ubuntu 24.04 runner image. Each job gets a new
# container of it (Sysbox runtime) and the container is deleted after the
# job. ci-image.service builds it at first boot and again each week, so
# Ubuntu's security fixes come in. The base is pinned by digest and the
# runner by SHA-256 (variables.tf).
ARG BASE=ubuntu:24.04
FROM ${BASE}
ARG RUNNER_VERSION
ARG RUNNER_SHA256
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends \
      ca-certificates curl wget git gnupg lsb-release sudo jq yq unzip zip xz-utils zstd \
      file rsync openssh-client make gcc g++ shellcheck \
      python3 python3-venv python3-pip python3-yaml python3-jinja2 python3-cryptography \
      python3-packaging python3-resolvelib python3-jsonschema \
      docker.io iptables kmod procps iproute2 tzdata locales \
 && rm -rf /var/lib/apt/lists/*
RUN useradd -m -s /bin/bash -u 1001 runner \
 && usermod -aG docker runner \
 && echo 'runner ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/runner && chmod 0440 /etc/sudoers.d/runner \
 && install -d -o runner -g runner /opt/hostedtoolcache /home/runner/actions-runner
RUN curl -fsSL --proto '=https' -o /tmp/runner.tgz \
      "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz" \
 && echo "${RUNNER_SHA256}  /tmp/runner.tgz" | sha256sum -c --quiet - \
 && tar -xzf /tmp/runner.tgz -C /home/runner/actions-runner \
 && rm /tmp/runner.tgz \
 && /home/runner/actions-runner/bin/installdependencies.sh >/dev/null \
 && rm -rf /var/lib/apt/lists/* \
 && chown -R runner:runner /home/runner
COPY entrypoint.sh /usr/local/sbin/ci-entrypoint
ENTRYPOINT ["/usr/local/sbin/ci-entrypoint"]
