import aiohttp
from config import ETHERSCAN_API_KEY

contract_name_cache = {}

async def get_contract_name(address: str) -> str:
    if address in contract_name_cache:
        return contract_name_cache[address]

    if not ETHERSCAN_API_KEY:
        return ""
    
    url = f"https://api.etherscan.io/v2/api?chainid=1&module=contract&action=getsourcecode&address={address}&apikey={ETHERSCAN_API_KEY}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=5) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("status") == "1" and data.get("message") == "OK":
                        result = data.get("result", [])
                        if result and len(result) > 0:
                            name = result[0].get("ContractName", "")
                            if name:
                                contract_name_cache[address] = name
                            return name
    except Exception as e:
        print(f"Error fetching contract name from Etherscan: {e}")
    return ""

async def get_wallet_transactions(address: str, limit: int = 200) -> list:
    if not ETHERSCAN_API_KEY:
        return []
        
    url = f"https://api.etherscan.io/v2/api?chainid=1&module=account&action=txlist&address={address}&startblock=0&endblock=99999999&page=1&offset={limit}&sort=desc&apikey={ETHERSCAN_API_KEY}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("status") == "1" and data.get("message") == "OK":
                        return data.get("result", [])
    except Exception as e:
        print(f"Error fetching wallet transactions from Etherscan: {e}")
    return []

async def get_wallet_token_transactions(address: str, limit: int = 200) -> list:
    if not ETHERSCAN_API_KEY:
        return []
        
    url = f"https://api.etherscan.io/v2/api?chainid=1&module=account&action=tokentx&address={address}&startblock=0&endblock=99999999&page=1&offset={limit}&sort=desc&apikey={ETHERSCAN_API_KEY}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=10) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("status") == "1" and data.get("message") == "OK":
                        return data.get("result", [])
    except Exception as e:
        print(f"Error fetching wallet token transactions from Etherscan: {e}")
    return []
