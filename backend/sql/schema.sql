-- Phase 1 MySQL / MariaDB schema (XAMPP compatible).
-- The Flask app also creates these tables and seeds the built-in schemas on boot.
-- Run manually with: mysql -u root -p < backend/sql/schema.sql

CREATE DATABASE IF NOT EXISTS data_importer
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE data_importer;

CREATE TABLE IF NOT EXISTS target_schemas (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  name VARCHAR(150) NOT NULL,
  description TEXT NULL,
  fields_json JSON NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  UNIQUE KEY uq_target_schemas_name (name)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

CREATE TABLE IF NOT EXISTS import_jobs (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  schema_id INT UNSIGNED NOT NULL,
  original_filename VARCHAR(255) NOT NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'uploaded',
  total_rows INT UNSIGNED NOT NULL DEFAULT 0,
  valid_rows INT UNSIGNED NOT NULL DEFAULT 0,
  invalid_rows INT UNSIGNED NOT NULL DEFAULT 0,
  mapping_json JSON NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (id),
  KEY idx_import_jobs_schema_id (schema_id),
  KEY idx_import_jobs_status (status),
  CONSTRAINT fk_import_jobs_schema
    FOREIGN KEY (schema_id) REFERENCES target_schemas (id)
    ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

CREATE TABLE IF NOT EXISTS import_rows (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT,
  job_id INT UNSIGNED NOT NULL,
  row_number INT UNSIGNED NOT NULL,
  raw_data_json JSON NOT NULL,
  mapped_data_json JSON NULL,
  is_valid TINYINT(1) NOT NULL DEFAULT 0,
  errors_json JSON NOT NULL,
  PRIMARY KEY (id),
  KEY idx_import_rows_job_id (job_id),
  KEY idx_import_rows_job_valid (job_id, is_valid),
  CONSTRAINT fk_import_rows_job
    FOREIGN KEY (job_id) REFERENCES import_jobs (id)
    ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Built-in schemas. The application performs the same idempotent seed on boot.
INSERT INTO target_schemas (name, description, fields_json)
SELECT
  'Customer Contacts',
  'Standard contact records for CRM and marketing onboarding.',
  '[{"name":"full_name","type":"string","required":true},{"name":"email","type":"email","required":true},{"name":"phone","type":"string","required":false,"regex":"^[0-9+() -]{7,20}$"},{"name":"company","type":"string","required":false},{"name":"plan_tier","type":"string","required":true,"allowed_values":["free","pro","enterprise"]}]'
WHERE NOT EXISTS (SELECT 1 FROM target_schemas WHERE name = 'Customer Contacts');

INSERT INTO target_schemas (name, description, fields_json)
SELECT
  'Product Inventory',
  'Catalog records used to sync inventory into a storefront.',
  '[{"name":"sku","type":"string","required":true,"regex":"^[A-Z0-9][A-Z0-9-]{2,19}$"},{"name":"name","type":"string","required":true},{"name":"price","type":"number","required":true},{"name":"stock_qty","type":"integer","required":true},{"name":"category","type":"string","required":true,"allowed_values":["electronics","apparel","home","outdoors","other"]}]'
WHERE NOT EXISTS (SELECT 1 FROM target_schemas WHERE name = 'Product Inventory');
