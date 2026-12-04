-- ==================================================================
-- Animal Farming Germany: database schema
--
-- Every statement uses IF NOT EXISTS, so running this file against an
-- existing database is safe: it only adds what is missing.
--
-- Layers
--   1. Staging      discovery_candidates   one row per company per source
--   2. Enrichment   company_relevance, company_activity_enrichment
--   3. Resolved     resolved_companies (+ sectors, sources)
--                   one row per real company, merged across sources
--
-- Scope: sourcing companies only. Company profiles, sites and job
-- openings belong to a separate project that builds on this dataset.
-- ==================================================================


-- ------------------------------------------------------------------
-- 1. STAGING: raw company records from the member directories
-- ------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS discovery_candidates (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    company       TEXT NOT NULL,
    sector        TEXT,
    city          TEXT,
    postal_code   TEXT,
    address       TEXT,
    website       TEXT,
    email         TEXT,
    phone         TEXT,
    description   TEXT,
    source_name   TEXT NOT NULL,
    source_url    TEXT NOT NULL,
    collected_at  TEXT,

    -- The same company listed twice by one source is stored once.
    UNIQUE (source_name, company, address)
);


-- ------------------------------------------------------------------
-- 2. ENRICHMENT: evidence gathered from company websites
-- ------------------------------------------------------------------

-- First pass over VDMA machinery makers: homepage keyword check.
CREATE TABLE IF NOT EXISTS company_relevance (
    discovery_id           INTEGER PRIMARY KEY,
    company                TEXT,
    relevance              TEXT,   -- direct | indirect | crop_focused | unknown
    matched_keywords       TEXT,
    evidence_url           TEXT,
    classification_status  TEXT,   -- success | request_failed | ...
    checked_at             TEXT,
    FOREIGN KEY (discovery_id) REFERENCES discovery_candidates (id)
);

-- Second pass for companies the first pass left "unknown":
-- homepage plus up to three relevant sub-pages.
CREATE TABLE IF NOT EXISTS company_activity_enrichment (
    discovery_id       INTEGER PRIMARY KEY,
    company            TEXT,
    classification     TEXT,
    direct_keywords    TEXT,
    indirect_keywords  TEXT,
    crop_keywords      TEXT,
    evidence_urls      TEXT,
    pages_analyzed     INTEGER,
    status             TEXT,
    enriched_at        TEXT,
    FOREIGN KEY (discovery_id) REFERENCES discovery_candidates (id)
);


-- ------------------------------------------------------------------
-- 3. RESOLVED: one row per real-world company
-- ------------------------------------------------------------------

-- company_id is a hash of the normalised name, so it stays stable
-- between runs.
CREATE TABLE IF NOT EXISTS resolved_companies (
    company_id       TEXT PRIMARY KEY,
    company_name     TEXT NOT NULL,
    normalized_name  TEXT NOT NULL UNIQUE,
    website          TEXT,
    city             TEXT
);

-- A company can be active in several sectors.
CREATE TABLE IF NOT EXISTS resolved_company_sectors (
    company_id  TEXT NOT NULL,
    sector      TEXT NOT NULL,
    PRIMARY KEY (company_id, sector),
    FOREIGN KEY (company_id) REFERENCES resolved_companies (company_id)
);

-- Links every staging row back to its resolved company (lineage).
CREATE TABLE IF NOT EXISTS resolved_company_sources (
    company_id    TEXT NOT NULL,
    discovery_id  INTEGER NOT NULL UNIQUE,
    source_name   TEXT NOT NULL,
    PRIMARY KEY (company_id, discovery_id),
    FOREIGN KEY (company_id) REFERENCES resolved_companies (company_id)
);
