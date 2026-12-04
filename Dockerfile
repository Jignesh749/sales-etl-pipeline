FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# generate sample extracts, load them, then run data-quality checks and reports
CMD ["sh", "-c", "python -m etl.generate_data && python -m etl.pipeline && python -m etl.quality && python -m etl.report"]
