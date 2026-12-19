-- =============================================================================
-- MetalWorks - Dedicated MySQL 8 Database Bootstrap Script
-- Completely isolated: ONLY creates `metalworks_db` and `metalworks_user`.
-- Does NOT touch, modify, or drop any existing databases or users.
--
-- Run with your MySQL root account:
--   mysql -u root -p < database/init_db.sql
--
-- Before running, replace 'CHANGE_ME_METALWORKS_DB_PASS' below with a strong
-- password and set the EXACT same value in your `.env` file as DB_PASSWORD.
-- =============================================================================

CREATE DATABASE IF NOT EXISTS `metalworks_db`
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'metalworks_user'@'localhost'
    IDENTIFIED BY 'CHANGE_ME_METALWORKS_DB_PASS';

CREATE USER IF NOT EXISTS 'metalworks_user'@'127.0.0.1'
    IDENTIFIED BY 'CHANGE_ME_METALWORKS_DB_PASS';

GRANT ALL PRIVILEGES ON `metalworks_db`.* TO 'metalworks_user'@'localhost';
GRANT ALL PRIVILEGES ON `metalworks_db`.* TO 'metalworks_user'@'127.0.0.1';

FLUSH PRIVILEGES;

SELECT 'metalworks_db and metalworks_user are ready (no other databases modified).' AS status;
