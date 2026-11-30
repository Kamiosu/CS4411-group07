# Benchmark client: sysbench, a MySQL client, and Python with matplotlib for
# charts. Built for Experiment 5; any experiment may reuse it. Scripts are
# mounted from ../scripts, so editing them needs no rebuild.
FROM ubuntu:24.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      sysbench mysql-client python3 python3-matplotlib \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /results
