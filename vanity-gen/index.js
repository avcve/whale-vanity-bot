require("dotenv").config();

const { generateWallet } = require("./utils/eth");
const { matchesPattern } = require("./utils/matcher");
const { estimateAttempts } = require("./utils/difficulty");

const prefix = process.argv[2] || "13d";
const suffix = process.argv[3] || "aa3";

if (!prefix && !suffix) {
  console.log("Usage: node index.js <prefix> <suffix>");
  process.exit(1);
}

const { totalChars, expectedAttempts } = estimateAttempts(prefix, suffix);

console.log("======================================");
console.log(" Similar Wallet Generator - MVP v0");
console.log("======================================");
console.log(`Target Prefix: ${prefix || "(none)"}`);
console.log(`Target Suffix: ${suffix || "(none)"}`);
console.log(`Fixed Chars:   ${totalChars}`);
console.log(`Expected Avg Attempts: ${expectedAttempts.toLocaleString()}`);
console.log("Searching...\n");

let attempts = 0;
const start = Date.now();

while (true) {
  attempts++;

  const wallet = generateWallet();

  if (matchesPattern(wallet.address, prefix, suffix)) {
    const elapsedMs = Date.now() - start;
    const elapsedSec = (elapsedMs / 1000).toFixed(2);
    const rate = (attempts / (elapsedMs / 1000 || 1)).toFixed(2);

    console.log("\nMATCH FOUND!\n");
    console.log(`Address:     ${wallet.address}`);
    console.log(`Private Key: ${wallet.privateKey}`);
    console.log(`Public Key:  ${wallet.publicKey}`);
    console.log("");
    console.log(`Attempts:    ${attempts.toLocaleString()}`);
    console.log(`Elapsed:     ${elapsedSec}s`);
    console.log(`Attempts/s:  ${rate}`);
    break;
  }

  if (attempts % 10000 === 0) {
    const elapsedMs = Date.now() - start;
    const elapsedSec = (elapsedMs / 1000).toFixed(2);
    const rate = (attempts / (elapsedMs / 1000 || 1)).toFixed(2);

    process.stdout.write(
      `\rAttempts: ${attempts.toLocaleString()} | Elapsed: ${elapsedSec}s | Rate: ${rate}/s`
    );
  }
}
