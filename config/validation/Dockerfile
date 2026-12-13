FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash python3 python3-yaml cloud-init nftables haproxy openssl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
