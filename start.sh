#!/bin/bash
echo "=========================================="
echo "  Nomora - Pharma Compliance Platform"
echo "=========================================="
echo ""

# Start RAG API (Python FastAPI) in background
echo "[1/2] Starting RAG API on port 8000..."
cd rag
pip install fastapi uvicorn pydantic google-genai --quiet --break-system-packages 2>/dev/null || pip install fastapi uvicorn pydantic google-genai --quiet 2>/dev/null
uvicorn rag_api:app --host 0.0.0.0 --port 8000 --reload &
RAG_PID=$!
cd ..

sleep 3
echo "      RAG API running at http://localhost:8000"
echo ""

# Start Node.js backend
echo "[2/2] Starting Node.js backend on port 3000..."
cd backend
npm install --silent 2>/dev/null
npm run dev &
NODE_PID=$!
cd ..

echo ""
echo "=========================================="
echo "  App ready: http://localhost:3000"
echo "  RAG API:   http://localhost:8000"
echo "=========================================="
echo ""
echo "Press Ctrl+C to stop both servers."

trap "kill $RAG_PID $NODE_PID 2>/dev/null; echo 'Servers stopped.'" EXIT
wait
