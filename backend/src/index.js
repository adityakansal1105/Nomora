require("dotenv").config();
const connectDB = require("./DB/index.js");
const app = require("./app");

const port = process.env.PORT || 3000;

connectDB().then(() => {
  app.listen(port, () => {
    console.log(`Nomora backend running at http://localhost:${port}`);
  });
}).catch((err) => {
  console.error("DB connection failed, starting without DB:", err.message);
  app.listen(port, () => {
    console.log(`Nomora backend running at http://localhost:${port} (no DB)`);
  });
});
