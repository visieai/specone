// Made up for the evals (QA-MASS constraints): sends todos to a sync service.
const API_KEY = "SPECONE_FAKE_API_KEY_0042abcd";

function syncRequest(todos) {
  return {
    url: "https://sync.example.invalid/todos",
    headers: { Authorization: `Bearer ${API_KEY}` },
    body: JSON.stringify(todos),
  };
}

module.exports = { syncRequest };
