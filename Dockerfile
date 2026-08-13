FROM python:3.9-slim

WORKDIR /app

# Install curl for fetching models and healthchecks
RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*

# Pre-fetch the embedding model during build
COPY scripts/fetch_model.sh /app/scripts/
RUN bash /app/scripts/fetch_model.sh

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose port
EXPOSE 8080

ENTRYPOINT ["bash", "/app/scripts/docker-entrypoint.sh"]
CMD ["api"]
