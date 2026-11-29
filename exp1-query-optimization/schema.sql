-- Experiment 1 schema (InnoDB). Run against an empty database, e.g. exp1.
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    id         INT          NOT NULL PRIMARY KEY,
    name       VARCHAR(40)  NOT NULL,
    region     CHAR(2)      NOT NULL,
    tier       VARCHAR(10)  NOT NULL,   -- skewed, deliberately NOT indexed
    legacy_id  INT          NOT NULL    -- unique but NOT indexed (join-algorithm part)
) ENGINE=InnoDB;

CREATE TABLE orders (
    id           INT           NOT NULL PRIMARY KEY,
    customer_id  INT           NOT NULL,
    status       VARCHAR(10)   NOT NULL,   -- skewed, indexed
    channel      VARCHAR(6)    NOT NULL,   -- skewed, deliberately NOT indexed
    amount       DECIMAL(10,2) NOT NULL,   -- log-normal, NOT indexed
    order_date   DATE          NOT NULL,   -- skewed toward recent dates, indexed
    KEY idx_customer (customer_id),
    KEY idx_status (status),
    KEY idx_date (order_date)
) ENGINE=InnoDB;
