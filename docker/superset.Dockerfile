# Superset with the DuckDB driver added (the official image ships without it).
FROM apache/superset:5.0.0
USER root
RUN . /app/.venv/bin/activate && uv pip install --no-cache duckdb duckdb-engine
COPY docker/superset_config.py docker/superset-init.sh /app/docker/
RUN chmod +x /app/docker/superset-init.sh
USER superset
ENV SUPERSET_CONFIG_PATH=/app/docker/superset_config.py
CMD ["/app/docker/superset-init.sh"]
