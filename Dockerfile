# Dockerfile - Amazing Customer Segmentation API
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY serving/ ./serving/
COPY etl-pipeline.py .
COPY segmentation-model.py .

# Create necessary directories
RUN mkdir -p /app/models /app/results /app/data

# Set environment variables
ENV PYTHONPATH="/app:${PYTHONPATH}"
ENV MODEL_PATH="/app/models"
ENV PYTHONUNBUFFERED=1

# Expose port
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# Run the application
CMD ["python", "-m", "serving.api"]