-- Run this script connected as SYSDBA inside your Pluggable Database (e.g., ALTER SESSION SET CONTAINER = ORCLPDB;)

--  Creating dedicated schema owner for Sentinel-ETL
CREATE USER sentinel_user IDENTIFIED BY "SentinelPass2026!"
    DEFAULT TABLESPACE USERS
    TEMPORARY TABLESPACE TEMP
    QUOTA UNLIMITED ON USERS;

--  Granting minimum required privileges 
GRANT CREATE SESSION TO sentinel_user;
GRANT CREATE TABLE TO sentinel_user;
GRANT CREATE SEQUENCE TO sentinel_user;
GRANT CREATE VIEW TO sentinel_user;
GRANT CREATE PROCEDURE TO sentinel_user;
