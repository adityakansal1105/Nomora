const { analyzeWithRAG, chatWithRAG, getLatestResults } = require("../utils/ai.service");
const Analysis = require("../models/analysis.model");

const analyze = async (req, res) => {
  try {
    const input = req.body;
    if (!input) return res.status(400).json({ error: "No input provided" });

    const result = await analyzeWithRAG(input);

    // Save to MongoDB if available
    try {
      const doc = new Analysis({
        companyName: input.company?.name,
        input,
        result,
        createdAt: new Date(),
      });
      await doc.save();
      console.log("Analysis saved to DB");
    } catch (dbErr) {
      console.warn("DB save skipped:", dbErr.message);
    }

    res.json(result);
  } catch (error) {
    console.error("Analyze Error:", error);
    res.status(500).json({ error: "Internal server error" });
  }
};

const chat = async (req, res) => {
  try {
    const { question, use_llm, context } = req.body;
    if (!question) return res.status(400).json({ error: "No question provided" });
    const result = await chatWithRAG(question, use_llm, context || null);
    res.json(result);
  } catch (error) {
    console.error("Chat Error:", error);
    res.status(500).json({ error: "Chat error", answer: "Sorry, chat is unavailable right now." });
  }
};

const getResults = async (req, res) => {
  try {
    const result = await getLatestResults();
    res.json(result);
  } catch (error) {
    res.status(500).json({ error: "Could not fetch results" });
  }
};

module.exports = { analyze, chat, getResults };
