import asyncio
from scanner import WhaleScanner

async def main():
    scanner = WhaleScanner()
    # A known Binance hot wallet or standard whale wallet
    target = "0x28C6c06298d514Db089934071355E5743bf21d60"
    
    print(f"Testing deep scan BOTH for {target}...")
    results = await scanner.deep_scan_wallet(target, 50, "both")
    print(f"Total counterparties found: {len(results)}")
    
    for r in results[:5]:
        peer_addr = r['address']
        
        sent_parts = []
        if r['eth_sent'] > 0: sent_parts.append(f"{r['eth_sent']:.4f} ETH")
        for sym, amt in sorted(r.get('tokens_sent', {}).items(), key=lambda x: x[1], reverse=True)[:3]:
            if amt > 0: sent_parts.append(f"{amt:.4f} {sym}" if amt < 1000 else f"{amt:,.0f} {sym}")
        sent_str = ", ".join(sent_parts) if sent_parts else "0.0000 ETH"
        
        recv_parts = []
        if r['eth_received'] > 0: recv_parts.append(f"{r['eth_received']:.4f} ETH")
        for sym, amt in sorted(r.get('tokens_received', {}).items(), key=lambda x: x[1], reverse=True)[:3]:
            if amt > 0: recv_parts.append(f"{amt:.4f} {sym}" if amt < 1000 else f"{amt:,.0f} {sym}")
        recv_str = ", ".join(recv_parts) if recv_parts else "0.0000 ETH"
        
        print(f"Peer: {peer_addr}")
        print(f"Sent: {sent_str} | Received: {recv_str}")
        print(f"Txs: {r['tx_count']}, IN: {r['tx_in_count']}, OUT: {r['tx_out_count']}")
        print("-")

if __name__ == "__main__":
    asyncio.run(main())
