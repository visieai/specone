// Made up for the evals (QA-MASS constraints). Routes are Express handlers.
import express from "express";

const app = express();

app.get("/todos", (req, res) => {
  res.json([]);
});

export default app;
