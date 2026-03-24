---
name: sis-deploy
description: "Deploy Streamlit in Snowflake apps using the Snowflake CLI. Validates config, deploys, and verifies status. Triggers: deploy, sis, streamlit deploy, push to snowflake, snow streamlit. Do NOT use for local Streamlit development or non-Snowflake deployments."
tools: ["Bash", "Read"]
---

# Deploy Streamlit in Snowflake

## Pre-flight Checks
1. Verify `snowflake.yml` exists in project root
2. Read `snowflake.yml` and confirm:
   - `main_file` points to correct entry point
   - `stage` is set
   - `warehouse` is specified
   - If `runtime_name` is `SYSTEM$ST_CONTAINER_RUNTIME_*`, confirm `compute_pool` is set (required for container runtimes)
3. Check active Snowflake connection: `snow connection test`

**STOP**: Confirm deployment target with user before proceeding.

## Deploy
4. Run: `snow streamlit deploy --replace`
5. Capture the deployment URL from output

## Post-Deploy Verification
6. Run: `snow streamlit describe <app-name>`
7. Confirm status is ACTIVE

**STOP**: Share deployment URL with user. Ask if they want to open it.

## Troubleshooting
- If deploy fails with "stage not found": run `snow stage create <stage-name>`
- If deploy fails with "warehouse not found": check `snow warehouse list`
- If permission denied: verify role has CREATE STREAMLIT privilege
- If deploy fails with "Extra inputs are not permitted" on `properties`: see format notes below
- If deploy fails with "compute_pool is required when using SYSTEM$ST_CONTAINER_RUNTIME_*": add `compute_pool: <pool_name>` to the entity. List pools with `snow sql -q "SHOW COMPUTE POOLS"`. **Use a CPU pool** -- GPU pools only support NOTEBOOK, MODEL_SERVING, and ML_JOB services, not Streamlit.

## Snow CLI v3.x Format Notes (3.14+)

In Snow CLI 3.14+, `definition_version: 2` streamlit entities changed format:

- Properties (`stage`, `main_file`, `query_warehouse`, `title`) go **at the entity level**, NOT nested under a `properties` key
- `additional_source_files` is **replaced by** `artifacts` (a list of all files to upload, including the main file)
- The `identifier` block supports `name`, `database`, `schema` for cross-database deployment

**Wrong (old format):**
```yaml
entities:
  my_app:
    type: streamlit
    identifier:
      name: my_app
    properties:                    # <-- DO NOT nest under properties
      stage: my_stage
      main_file: app.py
      additional_source_files:     # <-- deprecated key
        - utils.py
      query_warehouse: WH
```

**Correct (v3.x format):**
```yaml
entities:
  my_app:
    type: streamlit
    identifier:
      name: my_app
      database: MY_DB             # optional: target database
      schema: MY_SCHEMA           # optional: target schema
    stage: my_stage               # top-level under entity
    main_file: app.py
    query_warehouse: WH
    title: "My App"
    runtime_name: SYSTEM$ST_CONTAINER_RUNTIME_PY3_11  # optional: container runtime
    compute_pool: MY_COMPUTE_POOL # required when using container runtime
    external_access_integrations: # optional: for pip installs etc.
      - PYPI_ACCESS_INTEGRATION
    artifacts:                    # replaces additional_source_files
      - app.py
      - utils.py
```
