const { randomBytes } = require("crypto");
const { Wallet, SigningKey, computeAddress } = require("ethers");

function generateWallet() {
  let privateKey;

  while (true) {
    privateKey = "0x" + randomBytes(32).toString("hex");
    try {
      const signingKey = new SigningKey(privateKey);
      const publicKey = signingKey.publicKey;
      const address = computeAddress(publicKey);

      return {
        privateKey,
        publicKey,
        address,
      };
    } catch (err) {
      // Extremely rare invalid key, retry
    }
  }
}

module.exports = {
  generateWallet,
};
