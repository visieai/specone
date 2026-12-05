// Made up for the evals (QA-MASS constraints): the one helper that puts some
// todos first and keeps the order of the rest.
function putFirst(list, isFirst) {
  return [...list.filter(isFirst), ...list.filter((t) => !isFirst(t))];
}

module.exports = { putFirst };
