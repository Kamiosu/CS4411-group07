CREATE DATABASE IF NOT EXISTS exp2_lab;
USE exp2_lab;

DROP TABLE IF EXISTS accounts_innodb;
DROP TABLE IF EXISTS accounts_aria;
DROP TABLE IF EXISTS isolation_test;
DROP TABLE IF EXISTS deadlock_test;

-- InnoDB: Row-level locking, MVCC, full ACID rollback, deadlock detection
CREATE TABLE accounts_innodb (
    account_id INT PRIMARY KEY,
    owner_name VARCHAR(64) NOT NULL,
    balance DECIMAL(12, 2) NOT NULL DEFAULT 1000.00,
    update_count INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Aria: Table-level locking, crash-safe (TRANSACTIONAL=1) but non-transactional (no ROLLBACK)
CREATE TABLE accounts_aria (
    account_id INT PRIMARY KEY,
    owner_name VARCHAR(64) NOT NULL,
    balance DECIMAL(12, 2) NOT NULL DEFAULT 1000.00,
    update_count INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=Aria TRANSACTIONAL=1;

-- Helper table for InnoDB isolation level tests
CREATE TABLE isolation_test (
    id INT PRIMARY KEY,
    val INT NOT NULL
) ENGINE=InnoDB;

-- Helper table for InnoDB deadlock induction
CREATE TABLE deadlock_test (
    id INT PRIMARY KEY,
    val INT NOT NULL
) ENGINE=InnoDB;
