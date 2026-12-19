-- MySQL 8 schema. The app creates these tables automatically on first start,
-- so you only need this file if you want to set the database up by hand.

CREATE DATABASE IF NOT EXISTS economic_data
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE economic_data;

CREATE TABLE IF NOT EXISTS countries (
  code VARCHAR(3)   NOT NULL,            -- ISO alpha-3, e.g. IND
  name VARCHAR(100) NOT NULL,
  PRIMARY KEY (code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS indicators (
  code VARCHAR(40)  NOT NULL,            -- World Bank code, e.g. FP.CPI.TOTL.ZG
  name VARCHAR(200) NOT NULL,
  unit VARCHAR(60)  NOT NULL DEFAULT '',
  PRIMARY KEY (code)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS observations (
  id             INT           NOT NULL AUTO_INCREMENT,
  country_code   VARCHAR(3)    NOT NULL,
  indicator_code VARCHAR(40)   NOT NULL,
  year           INT           NOT NULL,
  value          DECIMAL(12,4) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_country_indicator_year (country_code, indicator_code, year),
  KEY ix_observations_indicator_year (indicator_code, year),
  CONSTRAINT fk_obs_country   FOREIGN KEY (country_code)   REFERENCES countries (code)  ON DELETE CASCADE,
  CONSTRAINT fk_obs_indicator FOREIGN KEY (indicator_code) REFERENCES indicators (code) ON DELETE CASCADE
) ENGINE=InnoDB;
