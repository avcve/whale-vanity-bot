function estimateAttempts(prefix = "", suffix = "") {
  const totalChars =
    prefix.replace(/^0x/, "").length + suffix.replace(/^0x/, "").length;

  const expectedAttempts = Math.pow(16, totalChars);

  return {
    totalChars,
    expectedAttempts,
  };
}

module.exports = {
  estimateAttempts,
};
