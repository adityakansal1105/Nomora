const cors = require("cors");
const path = require("path");
const express = require("express");

const app = express();

app.use(express.static(path.join(__dirname, "../../frontend")));
app.use(cors());
app.use(express.json());

const analyzeRoutes = require("./routes/analyze.routes");
app.use("/api", analyzeRoutes);

app.get("/", (req, res) => {
  res.sendFile(path.join(__dirname, "../../frontend/index.html"));
});

module.exports = app;
