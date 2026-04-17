from web3 import AsyncWeb3, AsyncHTTPProvider
from config import ETH_RPC_URL, MIN_WHALE_ETH, SCAN_MINUTES
from utils import wei_to_eth
from etherscan import get_wallet_transactions, get_wallet_token_transactions
import asyncio


class WhaleScanner:
    def __init__(self):
        self.w3 = AsyncWeb3(AsyncHTTPProvider(ETH_RPC_URL))

    async def is_ready(self) -> bool:
        return await self.w3.is_connected()

    async def scan_recent_eth_transfers(self, min_eth: float = MIN_WHALE_ETH, minutes: int = SCAN_MINUTES):
        latest_block = await self.w3.eth.get_block("latest")
        latest_number = latest_block["number"]
        latest_ts = latest_block["timestamp"]
        cutoff = latest_ts - (minutes * 60)

        transfers = []
        current = latest_number
        block_timestamps = {}

        while current >= 0:
            block = await self.w3.eth.get_block(current, full_transactions=True)
            if block["timestamp"] < cutoff:
                break
            
            block_timestamps[block["number"]] = block["timestamp"]

            for tx in block["transactions"]:
                value_eth = wei_to_eth(tx["value"])
                if value_eth >= min_eth:
                    transfers.append({
                        "block": block["number"],
                        "timestamp": block["timestamp"],
                        "hash": tx["hash"].hex(),
                        "from": tx["from"],
                        "to": tx["to"],
                        "eth": value_eth,
                        "type": "ETH"
                    })

            current -= 1
            
        cutoff_block = current + 1
        
        from config import WETH_ADDRESS
        TRANSFER_EVENT_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
        
        try:
            import aiohttp
            weth_logs = []
            async with aiohttp.ClientSession() as session:
                for chunk_start in range(cutoff_block, latest_number + 1, 10):
                    chunk_end = min(chunk_start + 9, latest_number)
                    payload = {
                        "jsonrpc": "2.0",
                        "method": "eth_getLogs",
                        "params": [{
                            "fromBlock": hex(chunk_start),
                            "toBlock": hex(chunk_end),
                            "address": "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
                            "topics": [TRANSFER_EVENT_TOPIC]
                        }],
                        "id": 1
                    }
                    async with session.post(ETH_RPC_URL, json=payload) as resp:
                        resp_data = await resp.json()
                        if resp_data.get("result"):
                            weth_logs.extend(resp_data["result"])
                        elif resp_data.get("error"):
                            print("Alchemy RPC error:", resp_data["error"])
            
            for log in weth_logs:
                if len(log["topics"]) == 3:
                    try:
                        from_addr = "0x" + log["topics"][1][-40:]
                        to_addr = "0x" + log["topics"][2][-40:]
                        from_addr = self.w3.to_checksum_address(from_addr)
                        to_addr = self.w3.to_checksum_address(to_addr)
                        
                        value_wei = int(log["data"], 16)
                        value_eth = wei_to_eth(value_wei)
                        
                        if value_eth >= min_eth:
                            block_num = int(log["blockNumber"], 16)
                            ts = block_timestamps.get(block_num)
                            if not ts:
                                b = await self.w3.eth.get_block(block_num)
                                ts = b["timestamp"]
                                block_timestamps[block_num] = ts
                                
                            transfers.append({
                                "block": block_num,
                                "timestamp": ts,
                                "hash": log["transactionHash"],
                                "from": from_addr,
                                "to": to_addr,
                                "eth": value_eth,
                                "type": "WETH"
                            })
                    except Exception as e:
                        print(f"Error parsing WETH log: {e}")
        except Exception as e:
            print(f"Error getting WETH logs: {e}")

        transfers.sort(key=lambda x: x["block"], reverse=True)

        return transfers

    async def deep_scan_wallet(self, target_address: str, tx_limit: int, direction: str = "both") -> list:
        txs, tokentxs = await asyncio.gather(
            get_wallet_transactions(target_address, tx_limit),
            get_wallet_token_transactions(target_address, tx_limit)
        )
        
        counterparties = {}
        target_lower = target_address.lower()
        
        all_txs = []
        for t in txs:
            t["_is_token"] = False
            all_txs.append(t)
        for t in tokentxs:
            t["_is_token"] = True
            all_txs.append(t)

        for tx in all_txs:
            if tx.get("isError") != "0" and not tx.get("_is_token"):
                continue
                
            from_addr = tx.get("from", "").lower()
            to_addr = tx.get("to", "").lower()
            
            if from_addr == target_lower:
                peer = to_addr
                is_out = True
            elif to_addr == target_lower:
                peer = from_addr
                is_out = False
            else:
                continue
            
            if not peer:
                continue
                
            try:
                peer_checksum = self.w3.to_checksum_address(peer)
            except Exception:
                continue
                
            if peer_checksum not in counterparties:
                counterparties[peer_checksum] = {
                    "address": peer_checksum,
                    "eth_sent": 0.0,
                    "eth_received": 0.0,
                    "tokens_sent": {},
                    "tokens_received": {},
                    "tx_out_count": 0,
                    "tx_in_count": 0,
                    "tx_count": 0,
                    "last_seen": 0
                }
                
            entry = counterparties[peer_checksum]
            entry["tx_count"] += 1
            ts = int(tx.get("timeStamp", "0"))
            if ts > entry["last_seen"]:
                entry["last_seen"] = ts
                
            if tx.get("_is_token"):
                try:
                    dec_str = tx.get("tokenDecimal")
                    decimals = int(dec_str) if dec_str else 18
                except ValueError:
                    decimals = 18
                    
                try:
                    val_float = int(tx.get("value", "0")) / (10 ** decimals)
                except ValueError:
                    val_float = 0.0
                    
                symbol = tx.get("tokenSymbol", "UNKNOWN")
                
                if is_out:
                    entry["tokens_sent"][symbol] = entry["tokens_sent"].get(symbol, 0.0) + val_float
                    entry["tx_out_count"] += 1
                else:
                    entry["tokens_received"][symbol] = entry["tokens_received"].get(symbol, 0.0) + val_float
                    entry["tx_in_count"] += 1
            else:
                value_wei = int(tx.get("value", "0"))
                value_eth = wei_to_eth(value_wei)
                
                if is_out:
                    entry["eth_sent"] += value_eth
                    entry["tx_out_count"] += 1
                else:
                    entry["eth_received"] += value_eth
                    entry["tx_in_count"] += 1

        results = list(counterparties.values())
        
        if direction == "out":
            results.sort(key=lambda x: (x["tx_out_count"], x["eth_sent"]), reverse=True)
            results = [r for r in results if r["tx_out_count"] > 0]
        elif direction == "in":
            results.sort(key=lambda x: (x["tx_in_count"], x["eth_received"]), reverse=True)
            results = [r for r in results if r["tx_in_count"] > 0]
        else:
            results.sort(key=lambda x: (x["tx_count"], x["eth_sent"]), reverse=True)
            
        return results
