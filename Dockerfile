FROM firdaussahran/netlab-mininet:1.0

USER root

RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y \
    libyang2-tools iptables \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /TerasHub-Repo

CMD ["bash"]
