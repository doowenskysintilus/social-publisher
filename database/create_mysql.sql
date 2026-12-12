-- Run as a MySQL administrator. Replace CHANGE_ME before executing.
CREATE DATABASE IF NOT EXISTS social_publisher
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'social_publisher'@'localhost' IDENTIFIED BY 'CHANGE_ME';
CREATE USER IF NOT EXISTS 'social_publisher'@'127.0.0.1' IDENTIFIED BY 'CHANGE_ME';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, INDEX, ALTER, REFERENCES, EXECUTE
  ON social_publisher.* TO 'social_publisher'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, INDEX, ALTER, REFERENCES, EXECUTE
  ON social_publisher.* TO 'social_publisher'@'127.0.0.1';
FLUSH PRIVILEGES;

-- Then run Flask-Migrate from backend/. The application tables are created by Alembic,
-- not duplicated in this script, so there is one authoritative schema definition.
