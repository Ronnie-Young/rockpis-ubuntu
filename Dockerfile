FROM ubuntu:24.04
WORKDIR /build
COPY scripts/prepare.sh /tmp/install-tools
RUN bash /tmp/install-tools && rm -rf /var/lib/apt/lists/*
ENTRYPOINT ["/bin/bash", "./build.sh"]
