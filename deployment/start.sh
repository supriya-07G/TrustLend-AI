#!/bin/sh
# Starts the local test chain, deploys Lending.sol, then serves the API and UI on $PORT.
set -e
cd /app/blockchain
npx hardhat node --hostname 127.0.0.1 > /tmp/hardhat.log 2>&1 &
for i in $(seq 1 60); do
  node -e "fetch('http://127.0.0.1:8545',{method:'POST',headers:{'content-type':'application/json'},body:'{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"eth_chainId\",\"params\":[]}'}).then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))" && break
  sleep 1
done
node deploy.cjs
cd /app
exec uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-8000}"
