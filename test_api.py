import asyncio, aiohttp, os
from dotenv import load_dotenv
load_dotenv("/home/doom/whale-vanity-bot/.env")
apikey = os.getenv("ETHERSCAN_API_KEY")
address = "0x28C6c06298d514Db089934071355E5743bf21d60"
url = f"https://api.etherscan.io/v2/api?chainid=1&module=account&action=txlist&address={address}&startblock=0&endblock=99999999&page=1&offset=5&sort=desc&apikey={apikey}"
async def check():
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as r:
            data = await r.json()
            res = data.get("result", [])
            print("Status:", data.get("status"), "Msg:", data.get("message"))
            for i, tx in enumerate(res):
                print(f"{i}: ts={tx.get('timeStamp')} value={tx.get('value')} from={tx.get('from')} to={tx.get('to')}")
asyncio.run(check())
