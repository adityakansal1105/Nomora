const express = require("express");
const router = express.Router();
const { analyze, chat, getResults } = require("../controllers/analyze.controller");

router.post("/analyze", analyze);
router.post("/chat", chat);
router.get("/results", getResults);

module.exports = router;
