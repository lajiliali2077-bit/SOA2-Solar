FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

# Node + npm : snarkjs génère les preuves ZK Groth16 (Rôle 5, contracts/zk_runner.py).
# Sans Node dans l'image, l'agent lancé dans Docker échoue avec ZKProverUnavailable.
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs npm \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Dépendances JS du circuit (snarkjs, circomlib) installées avant le code, pour profiter du cache.
COPY contracts/zk/package.json contracts/zk/package-lock.json contracts/zk/
RUN cd contracts/zk && npm ci --omit=dev

COPY . .
EXPOSE 8000 8501 50051
CMD ["streamlit", "run", "dashboard/streamlit_command_center.py", "--server.port=8501", "--server.address=0.0.0.0"]
