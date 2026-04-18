const RAG_API = process.env.RAG_API_URL || "http://localhost:8000";

async function analyzeWithRAG(input) {
  try {
    const response = await fetch(`${RAG_API}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    });
    if (!response.ok) throw new Error(`RAG API error: ${response.status}`);
    const data = await response.json();
    console.log("RAG analyze response received");
    return data;
  } catch (error) {
    console.error("RAG analyze error:", error.message);
    throw error;
  }
}

async function chatWithRAG(question, use_llm = false, context = null) {
  try {
    const payload = { question, use_llm };
    if (context) payload.context = context;
    const response = await fetch(`${RAG_API}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`RAG chat error: ${response.status}`);
    return await response.json();
  } catch (error) {
    console.error("RAG chat error:", error.message);
    return { answer: "Chat service unavailable. Make sure the RAG API is running.", mode: "error" };
  }
}

async function getLatestResults() {
  const response = await fetch(`${RAG_API}/results`);
  if (!response.ok) throw new Error("Could not fetch results");
  return await response.json();
}

module.exports = { analyzeWithRAG, chatWithRAG, getLatestResults };
