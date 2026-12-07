-- 004_weather_snapshot_columns.sql: record where each cached forecast came from.
--
-- Purpose: PLAN.md says the weather cache stores the provider, the query, the
-- retrieval time and the expiry. fetched_at and expires_at already exist; this
-- adds the other two:
--   provider  which weather service answered, for example 'open-meteo'
--   query     the request that was sent, so a snapshot can be traced back to
--             exactly what was asked
-- Logic:
--   * 001 to 003 are already applied on Cloud SQL, so they are not edited; this
--     new file changes the existing table.
--   * Both columns are NOT NULL with a DEFAULT, so rows that already exist get a
--     value and code that does not send these columns yet keeps working.
--     An empty query means "not recorded".
--   * No new GRANTs or policies are needed: the existing table-level SELECT and
--     INSERT grants and the row-level security policies cover the new columns.
--   * IF NOT EXISTS makes it safe to run twice.
-- Run as postgres; the SET ROLE below switches to the owner role.

SET ROLE planb_migrator;

ALTER TABLE weather_snapshots
    ADD COLUMN IF NOT EXISTS provider text NOT NULL DEFAULT 'open-meteo',
    ADD COLUMN IF NOT EXISTS query    text NOT NULL DEFAULT '';

RESET ROLE;
