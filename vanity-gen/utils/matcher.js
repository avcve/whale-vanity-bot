function normalizeHex(input = "") {
  return input.toLowerCase().replace(/^0x/, "");
}

function matchesPattern(address, prefix = "", suffix = "") {
  const normalized = normalizeHex(address);
  const p = normalizeHex(prefix);
  const s = normalizeHex(suffix);

  if (p && !normalized.startsWith(p)) return false;
  if (s && !normalized.endsWith(s)) return false;

  return true;
}

module.exports = {
  normalizeHex,
  matchesPattern,
};
