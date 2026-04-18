const mongoose = require("mongoose");

const analysisSchema = new mongoose.Schema({
  companyName: String,
  input: mongoose.Schema.Types.Mixed,
  result: mongoose.Schema.Types.Mixed,
  createdAt: { type: Date, default: Date.now },
});

module.exports = mongoose.model("Analysis", analysisSchema);
