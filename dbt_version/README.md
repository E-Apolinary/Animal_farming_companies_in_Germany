# dbt version (Databricks)

The Python pipeline's step 20 rebuilt as a dbt project on Databricks, in
three layers. Python still does the scraping (steps 01–19); dbt takes over
from the staging table.

| Layer | Object | One row per | What happens |
|---|---|---|---|
| bronze | source `discovery_candidates` | company per directory | upload of `data/processed/discovery_candidates.csv` |
| silver | `silver_discovery_candidates` | company per directory | trim text, fix postcodes, normalise website / email / phone, remove contact text from descriptions, build `name_key`, drop repeats |
| gold | `gold_companies` | company | merge listings on `name_key`, keep the first known contact values, combine sectors and sources, flag shared websites |

The SQL uses Databricks functions (`min_by`, `collect_set`, `qualify`,
`sha2`), so it runs on Databricks only.

## Run it

1. **Produce the input.** Run the Python pipeline (at least step 20).
2. **Load it into bronze.** In Databricks, upload
   `discovery_candidates.csv` to a volume in `workspace.animal_farming_raw`,
   then use *Create table* on the file: table `discovery_candidates`,
   delimiter `;`, first row is header, escape character `"`,
   `postal_code` as string. Expect 1,168 rows.
3. **Connect.** Put your Databricks host, SQL warehouse `http_path` and
   access token in `~/.dbt/profiles.yml` under the profile `default`,
   then run `dbt debug`.
4. **Build and test:**

   ```bash
   cd dbt_version
   dbt build
   ```

   Expected: every test passes and `gold_companies` has 950 rows, the same
   as the Python pipeline.

## Tests

- `unique` / `not_null` in the yml files: keys and required columns.
- `assert_silver_description_has_no_contact_text`: no phone, email or
  "zur Website" text left in descriptions.

The matching rule lives in `macros/name_key.sql` and must stay identical
to `normalize_name()` in `scripts/20_resolve_companies.py`.
`tests/test_pipeline.py` checks this for every listing, in CI.
