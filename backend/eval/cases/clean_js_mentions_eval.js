// Parse user input safely; never call eval() on it.
function parseInput(text) {
  return JSON.parse(text);
}
