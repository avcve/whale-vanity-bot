import asyncio
import logging
from solana.rpc.async_api import AsyncClient
from config import SOLANA_RPC_URL, MIN_WHALE_SOL
from utils import short_address
import time

logger = logging.getLogger(__name__)

# Basic SPL tokens mapping for naming
KNOWN_TOKENS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "USDT",
    "So11111111111111111111111111111111111111112": "wSOL"
}

class SolanaWhaleScanner:
    def __init__(self):
        self.client = AsyncClient(SOLANA_RPC_URL)

    async def is_ready(self) -> bool:
        return await self.client.is_connected()

    async def scan_recent_sol_transfers(self, min_sol: float = MIN_WHALE_SOL, minutes: int = 1):
        """
        Scans a bounded number of recent Solana blocks for massive SOL or SPL transfers.
        We bound this severely for public RPCs because 1 minute = ~150 blocks.
        """
        try:
            slot_resp = await self.client.get_slot()
            current_slot = slot_resp.value
        except Exception as e:
            logger.error(f"Failed to get current slot: {e}")
            return []

        # Bound to max 30 blocks backward to avoid RPC ban for free tiers
        blocks_to_check = min(int(minutes * 150), 30)
        start_slot = current_slot - blocks_to_check

        transfers = []
        for slot in range(start_slot, current_slot + 1):
            try:
                block_resp = await self.client.get_block(slot, encoding="jsonParsed", max_supported_transaction_version=0)
                if not block_resp.value:
                    continue
                block = block_resp.value
                block_time = block.block_time or int(time.time())
                
                for tx_wrap in block.transactions:
                    tx = tx_wrap.transaction
                    meta = tx_wrap.meta
                    
                    if meta.err is not None:
                        continue
                        
                    tx_hash = str(tx.signatures[0])
                    
                    # 1. SPL Token Checks
                    if meta.pre_token_balances and meta.post_token_balances:
                        for post in meta.post_token_balances:
                            pre = next((p for p in meta.pre_token_balances if p.account_index == post.account_index), None)
                            pre_amt = float(pre.ui_token_amount.ui_amount or 0) if pre else 0.0
                            post_amt = float(post.ui_token_amount.ui_amount or 0)
                            
                            diff = post_amt - pre_amt
                            if diff >= min_sol:
                                mint = str(post.mint)
                                symbol = KNOWN_TOKENS.get(mint, mint)
                                
                                to_owner = str(post.owner) if hasattr(post, 'owner') and post.owner else str(tx.message.account_keys[post.account_index].pubkey)
                                
                                sender_owner = "Unknown Sender"
                                for op in meta.post_token_balances:
                                    if str(op.mint) == mint and op.account_index != post.account_index:
                                        opre = next((p for p in meta.pre_token_balances if p.account_index == op.account_index), None)
                                        opre_amt = float(opre.ui_token_amount.ui_amount or 0) if opre else 0.0
                                        opost_amt = float(op.ui_token_amount.ui_amount or 0)
                                        if opost_amt - opre_amt <= -diff * 0.95:
                                            sender_owner = str(op.owner) if hasattr(op, 'owner') and op.owner else str(tx.message.account_keys[op.account_index].pubkey)
                                            break
                                            
                                transfers.append({
                                    "block": slot,
                                    "timestamp": block_time,
                                    "hash": tx_hash,
                                    "from": sender_owner,
                                    "to": to_owner,
                                    "amt": diff,
                                    "type": symbol
                                })

                    # 2. Native SOL Checks
                    pre_bals = meta.pre_balances
                    post_bals = meta.post_balances
                    if pre_bals and post_bals:
                        for i in range(len(pre_bals)):
                            diff_lamports = post_bals[i] - pre_bals[i]
                            diff_sol = diff_lamports / 1e9
                            
                            if diff_sol >= min_sol:
                                acc = str(tx.message.account_keys[i].pubkey)
                                
                                sender_acc = "Network/Sender"
                                min_d = 0
                                for j in range(len(pre_bals)):
                                    if j != i:
                                        jd = (post_bals[j] - pre_bals[j]) / 1e9
                                        if jd < min_d:
                                            min_d = jd
                                            sender_acc = str(tx.message.account_keys[j].pubkey)
                                            
                                transfers.append({
                                    "block": slot,
                                    "timestamp": block_time,
                                    "hash": tx_hash,
                                    "from": sender_acc,
                                    "to": acc,
                                    "amt": diff_sol,
                                    "type": "SOL"
                                })
                                
            except Exception as e:
                # Normal for slots to be skipped on Solana, or slight generic RPC errs
                pass
                
            # Quick yield to avoid totally blocking loop
            await asyncio.sleep(0.1)

        transfers.sort(key=lambda x: x["amt"], reverse=True)
        return transfers


    async def deep_scan_wallet_sol(self, target_address: str, tx_limit: int, direction: str = "both") -> list:
        from solders.pubkey import Pubkey
        
        try:
            pubkey = Pubkey.from_string(target_address)
            sigs_resp = await self.client.get_signatures_for_address(pubkey, limit=tx_limit)
            if not sigs_resp.value:
                return []
                
            signatures = [s.signature for s in sigs_resp.value]
            counterparties = {}
            parsed_txs = []
            
            # Fetch batches of 25 to avoid heavy rate-limiting
            for i in range(0, len(signatures), 25):
                batch = signatures[i:i+25]
                tasks = [self.client.get_transaction(sig, encoding="jsonParsed", max_supported_transaction_version=0) for sig in batch]
                batch_resps = await asyncio.gather(*tasks, return_exceptions=True)
                for resp in batch_resps:
                    if not isinstance(resp, Exception) and resp and resp.value:
                        parsed_txs.append(resp.value)
                await asyncio.sleep(0.5)
                
            for tx_resp in parsed_txs:
                if not tx_resp or not tx_resp.transaction: continue
                meta = tx_resp.transaction.meta
                if meta.err is not None: continue
                
                msg = tx_resp.transaction.transaction.message
                accounts = [str(ak.pubkey) for ak in msg.account_keys]
                
                try:
                    target_idx = accounts.index(target_address)
                except ValueError:
                    continue
                    
                target_pre = meta.pre_balances[target_idx] if len(meta.pre_balances) > target_idx else 0
                target_post = meta.post_balances[target_idx] if len(meta.post_balances) > target_idx else 0
                
                sol_diff = target_post - target_pre
                
                # Check SPL token diffs for target
                target_token_diffs = []
                if meta.pre_token_balances and meta.post_token_balances:
                    for post in meta.post_token_balances:
                        owner = str(post.owner) if hasattr(post, 'owner') and post.owner else accounts[post.account_index]
                        if owner == target_address:
                            pre = next((p for p in meta.pre_token_balances if p.account_index == post.account_index), None)
                            pre_amt = float(pre.ui_token_amount.ui_amount or 0) if pre else 0.0
                            post_amt = float(post.ui_token_amount.ui_amount or 0)
                            tok_diff = post_amt - pre_amt
                            if abs(tok_diff) > 0:
                                target_token_diffs.append((str(post.mint), tok_diff))

                peer = None
                is_out = sol_diff < 0
                
                # If there are token diffs, use them to find peer
                if target_token_diffs:
                    for mint, tok_diff in target_token_diffs:
                        is_out = tok_diff < 0
                        opp_target = -tok_diff
                        best_match = None
                        best_diff = 0
                        
                        for post in meta.post_token_balances:
                            owner = str(post.owner) if hasattr(post, 'owner') and post.owner else accounts[post.account_index]
                            if owner == target_address or str(post.mint) != mint:
                                continue
                            pre = next((p for p in meta.pre_token_balances if p.account_index == post.account_index), None)
                            pre_amt = float(pre.ui_token_amount.ui_amount or 0) if pre else 0.0
                            post_amt = float(post.ui_token_amount.ui_amount or 0)
                            other_diff = post_amt - pre_amt
                            
                            # if we sent, find positive receiver. if we received, find negative sender
                            if (is_out and other_diff > best_diff) or (not is_out and other_diff < best_diff):
                                best_diff = other_diff
                                best_match = owner
                        
                        if best_match:
                            peer = best_match
                            break
                            
                # Fallback to SOL finding
                if not peer:
                    max_opp = 0
                    for i in range(len(accounts)):
                        if i == target_idx: continue
                        pre = meta.pre_balances[i] if len(meta.pre_balances) > i else 0
                        post = meta.post_balances[i] if len(meta.post_balances) > i else 0
                        opp_diff = post - pre
                        
                        if is_out and opp_diff > max_opp: 
                            max_opp = opp_diff
                            peer = accounts[i]
                        elif not is_out and opp_diff < max_opp: 
                            max_opp = opp_diff
                            peer = accounts[i]
                            
                if not peer:
                    continue
                    
                if peer not in counterparties:
                    counterparties[peer] = {
                        "address": peer, 
                        "sol_sent": 0.0, 
                        "sol_received": 0.0,
                        "tokens_sent": {},
                        "tokens_received": {},
                        "tx_out_count": 0, 
                        "tx_in_count": 0, 
                        "tx_count": 0
                    }
                    
                entry = counterparties[peer]
                entry["tx_count"] += 1
                
                # Assign SOL amounts
                abs_sol = abs(sol_diff) / 1e9
                if sol_diff < -0.0001:  # Filter out mere gas fees acting as 'sent'
                    entry["sol_sent"] += abs_sol
                elif sol_diff > 0:
                    entry["sol_received"] += abs_sol

                # Assign token amounts
                has_tokens = False
                for mint, tok_diff in target_token_diffs:
                    has_tokens = True
                    symbol = KNOWN_TOKENS.get(mint, mint)
                    if tok_diff < 0:
                        entry["tokens_sent"][symbol] = entry["tokens_sent"].get(symbol, 0.0) + abs(tok_diff)
                    elif tok_diff > 0:
                        entry["tokens_received"][symbol] = entry["tokens_received"].get(symbol, 0.0) + tok_diff
                        
                # Ensure it counts towards tx directions
                if is_out:
                    entry["tx_out_count"] += 1
                else:
                    entry["tx_in_count"] += 1

            results = list(counterparties.values())
            if direction == "out":
                results = [r for r in results if r["tx_out_count"] > 0]
                results.sort(key=lambda x: (x["tx_out_count"], x["sol_sent"]), reverse=True)
            elif direction == "in":
                results = [r for r in results if r["tx_in_count"] > 0]
                results.sort(key=lambda x: (x["tx_in_count"], x["sol_received"]), reverse=True)
            else:
                results.sort(key=lambda x: (x["tx_count"], x["sol_sent"] + x["sol_received"]), reverse=True)
                
            return results
        except Exception as e:
            logger.error(f"Deep scan sol error: {e}")
            return []


solana_scanner = SolanaWhaleScanner()
