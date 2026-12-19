# Single-container Railway image: React UI + FastAPI + local Hardhat chain + Helia IPFS.
# Demo only: the chain, IPFS blockstore and SQLite database reset whenever the container restarts.

FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ui /usr/local/bin/node /usr/local/bin/node
COPY --from=ui /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/* \
 && ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && useradd --create-home appuser
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY blockchain/package.json blockchain/package-lock.json ./blockchain/
RUN npm ci --prefix blockchain --omit=dev
COPY backend/storage/package.json backend/storage/package-lock.json ./backend/storage/
RUN npm ci --prefix backend/storage --omit=dev

COPY backend ./backend
COPY blockchain/Lending.sol blockchain/deploy.cjs blockchain/hardhat.config.js ./blockchain/
COPY models ./models
COPY ml ./ml
COPY genai ./genai
COPY prompts ./prompts
COPY document_schemas ./document_schemas
COPY sample_documents ./sample_documents
COPY deployment/start.sh ./deployment/start.sh
COPY --from=ui /ui/dist ./frontend/dist

RUN rm -rf backend/storage/blocks && mkdir -p backend/storage/blocks && sed -i 's/\r$//' deployment/start.sh backend/storage/unixfs.mjs && chown -R appuser:appuser /app && chmod +x deployment/start.sh
USER appuser

ENV APP_ENV=demo ALLOW_DEMO_AUTH=true CHAIN_ENABLED=true IPFS_ENABLED=true \
    BORROWER_MODEL_VERSION=V3 LENDER_MODEL_VERSION=V3 \
    CHAIN_RPC_URL=http://127.0.0.1:8545 DATABASE_URL=sqlite:////app/trustlend_demo.db PORT=8000
EXPOSE 8000
CMD ["./deployment/start.sh"]
