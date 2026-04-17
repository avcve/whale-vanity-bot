import asyncio
from solana_scanner import solana_scanner

async def main():
    # Binance hot wallet 1 or generic active wallet on solana
    target = "5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1"
    
    print(f"Testing deep_scan_sol BOTH for {target}...")
    results = await solana_scanner.deep_scan_wallet_sol(target, 50, "both")
    print(f"Total counterparties found: {len(results)}")
    
    for r in results[:5]:
        peer_addr = r['address']
        
        sent_parts = []
        if r['sol_sent'] > 0: sent_parts.append(f"{r['sol_sent']:.4f} SOL")
        for sym, amt in sorted(r.get('tokens_sent', {}).items(), key=lambda x: x[1], reverse=True)[:3]:
            if amt > 0: sent_parts.append(f"{amt:.4f} {sym}" if amt < 1000 else f"{amt:,.0f} {sym}")
        sent_str = ", ".join(sent_parts) if sent_parts else "0.0000 SOL"
        
        recv_parts = []
        if r['sol_received'] > 0: recv_parts.append(f"{r['sol_received']:.4f} SOL")
        for sym, amt in sorted(r.get('tokens_received', {}).items(), key=lambda x: x[1], reverse=True)[:3]:
            if amt > 0: recv_parts.append(f"{amt:.4f} {sym}" if amt < 1000 else f"{amt:,.0f} {sym}")
        recv_str = ", ".join(recv_parts) if recv_parts else "0.0000 SOL"
        
        print(f"Peer: {peer_addr}")
        print(f"Sent: {sent_str} | Received: {recv_str}")
        print(f"Txs: {r['tx_count']}, IN: {r['tx_in_count']}, OUT: {r['tx_out_count']}")
        print("-")

if __name__ == "__main__":
    asyncio.run(main())
