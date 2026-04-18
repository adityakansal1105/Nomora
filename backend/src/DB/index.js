const mongoose = require("mongoose");

const connectDB = async () => {
  try {
    const url = process.env.MONGODB_URL;
    if (!url) throw new Error("MONGODB_URL not set");
    const conn = await mongoose.connect(url);
    console.log(`✅ MongoDB Connected: ${conn.connection.host}`);
  } catch (error) {
    console.warn("⚠️  MongoDB not connected:", error.message);
  }
};

module.exports = connectDB;
