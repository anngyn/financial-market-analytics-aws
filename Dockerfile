FROM python:3.11-slim

WORKDIR /app

# System deps for pyarrow + pandas
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Create data dirs
RUN mkdir -p data/bronze data/silver data/gold sample_data

EXPOSE 8501

CMD ["make", "help"]
