-- macros/name_key.sql
-- Normalised company name used to match listings across sources.
-- Must stay identical to normalize_name() in scripts/20_resolve_companies.py:
--   lower + replace ß -> ss    Python casefold() (the only casefold difference
--                              that occurs in German company names)
--   [^\p{L}\p{N}_\s] -> ' '    anything that is not a letter, digit, underscore
--                              or space becomes a space (Python [^\w\s])
--   \s+ -> ' ' and trim        collapse runs of spaces, strip the ends
-- Apply it to the RAW name: symbols such as "/" or "+" must become spaces
-- here, not be deleted earlier, or "Nord/Ost" would turn into "nordost".
-- Checked against all 1,168 listings: same key as Python for every one
-- (tests/test_pipeline.py, which also runs in CI).
{% macro name_key(column) %}
    trim(regexp_replace(
        regexp_replace(replace(lower({{ column }}), 'ß', 'ss'), '[^\\p{L}\\p{N}_\\s]', ' '),
        '\\s+', ' '
    ))
{% endmacro %}
