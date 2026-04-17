import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ETH_RPC_URL = os.getenv("ETH_RPC_URL", "")
ETHERSCAN_API_KEY = os.getenv("ETHERSCAN_API_KEY", "")
MIN_WHALE_ETH = float(os.getenv("MIN_WHALE_ETH", "50"))
SCAN_MINUTES = int(os.getenv("SCAN_MINUTES", "20"))
DEEP_SCAN_TX_LIMIT = int(os.getenv("DEEP_SCAN_TX_LIMIT", "200"))
TOP_COUNTERPARTIES_LIMIT = int(os.getenv("TOP_COUNTERPARTIES_LIMIT", "10"))

PRIVATE_KEY = os.getenv("PRIVATE_KEY", "")
TOKEN_ADDRESS = os.getenv("TOKEN_ADDRESS", "")
ADMIN_IDS = [int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()]

SOLANA_RPC_URL = os.getenv("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
MIN_WHALE_SOL = float(os.getenv("MIN_WHALE_SOL", "500"))

WETH_ADDRESS = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
SOL_PRIVATE_KEY = os.getenv("SOL_PRIVATE_KEY", "")

if not TELEGRAM_BOT_TOKEN:
    print("Warning: TELEGRAM_BOT_TOKEN is not set")

if not ETH_RPC_URL:
    print("Warning: ETH_RPC_URL is not set")
