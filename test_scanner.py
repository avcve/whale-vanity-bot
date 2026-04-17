import asyncio
from config import ETHERSCAN_API_KEY
from scanner import WhaleScanner

async def main():
    scanner = WhaleScanner()
    eth_target = "0x28C6c06298d514Db089934071355E5743bf21d60"
    
    print("Testing ETH deep scan BOTH...")
    res_both = await scanner.deep_scan_wallet(eth_target, 50, "both")
    print(f"BOTH: {len(res_both)}")
    
    print("Testing ETH deep scan OUT...")
    res_out = await scanner.deep_scan_wallet(eth_target, 50, "out")
    print(f"OUT: {len(res_out)}")
    
    print("Testing ETH deep scan IN...")
    res_in = await scanner.deep_scan_wallet(eth_target, 50, "in")
    print(f"IN: {len(res_in)}")

if __name__ == "__main__":
    asyncio.run(main())
