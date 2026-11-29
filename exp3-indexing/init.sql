CREATE DATABASE IF NOT EXISTS benchmark_admin;

CREATE OR REPLACE PROCEDURE benchmark_admin.flush_rocksdb()
SQL SECURITY DEFINER
SET GLOBAL rocksdb_force_flush_memtable_now = ON;

GRANT EXECUTE ON PROCEDURE benchmark_admin.flush_rocksdb
TO 'benchmark'@'%'; 