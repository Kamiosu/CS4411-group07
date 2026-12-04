CREATE DATABASE IF NOT EXISTS experiment3;
CREATE DATABASE IF NOT EXISTS benchmark_admin;

GRANT ALL PRIVILEGES ON experiment3.* TO 'benchmark'@'%'
    IDENTIFIED BY 'group7';

CREATE OR REPLACE PROCEDURE benchmark_admin.flush_rocksdb()
SQL SECURITY DEFINER
SET GLOBAL rocksdb_force_flush_memtable_now = ON;

GRANT EXECUTE ON PROCEDURE benchmark_admin.flush_rocksdb
    TO 'benchmark'@'%';