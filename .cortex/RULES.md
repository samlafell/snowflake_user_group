# Spillage Monitor - Project Rules

## Package Management (Astral Trifecta)
- Install the below packages if we do not have them
- ALWAYS use `uv` for package management. Never use pip or conda.
- ALWAYS use `ruff` for linting. Run `ruff check --fix` before committing. (with UV)
- ALWAYS use `ty` for type checking. Run `ty check` before committing. (with UV)

## Snowflake Streamlit Patterns
- Use `from snowflake.snowpark.context import get_active_session` for session management
- Never hardcode credentials or connection strings
- Use `st.cache_data` with TTL for query results (default: 5 minutes)
- All SQL queries go in `queries.py`, not inline in `app.py`

## Code Style
- Use type hints on all function signatures
- Keep functions under 30 lines
- Use descriptive variable names (no single letters except loop counters)
