FROM mariadb:12.3.4-noble AS database

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        "mariadb-plugin-rocksdb=${MARIADB_VERSION}" \
    && printf '[mariadb]\nplugin_load_add=ha_rocksdb\n' \
        > /etc/mysql/mariadb.conf.d/rocksdb.cnf \
    && rm -rf /var/lib/apt/lists/*

COPY init.sql /docker-entrypoint-initdb.d/10-flush-rocksdb.sql
