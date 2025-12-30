###############################################################################
#                    STREAMLIT UI - Plagiarism Detection
#                    Interface utilisateur avec MinIO
###############################################################################

FROM python:3.11-slim

WORKDIR /app

# Installer Java (requis pour PySpark) et autres dépendances
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    openjdk-21-jre-headless \
    && rm -rf /var/lib/apt/lists/*

# Configuration Java pour PySpark
ENV JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
ENV PATH="${JAVA_HOME}/bin:${PATH}"

# Copier et installer les dépendances Python avec retries
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copier l'application
COPY app.py .
COPY streamlit_app.py .

# Port Streamlit
EXPOSE 8501

# Variables d'environnement
ENV MINIO_ENDPOINT=minio:9000
ENV MINIO_ACCESS_KEY=minioadmin
ENV MINIO_SECRET_KEY=minioadmin

# Healthcheck
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl --fail http://localhost:8501/_stcore/health || exit 1

# Lancer Streamlit avec la nouvelle app Enterprise
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
