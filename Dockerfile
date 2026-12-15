# One image for the pipeline (Dagster + dbt + ML) and the Streamlit dashboard.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 DO_NOT_TRACK=1 DAGSTER_HOME=/opt/dagster_home
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p $DAGSTER_HOME && cp docker/dagster.yaml $DAGSTER_HOME/ && cd dbt && dbt parse --quiet
EXPOSE 3000 8501
CMD ["dagster", "dev", "-h", "0.0.0.0", "-p", "3000", "-m", "trendscope.definitions"]
