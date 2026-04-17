import asyncio
from solana.rpc.async_api import AsyncClient
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solana.transaction import Transaction
from solders.system_program import transfer, TransferParams

async def test():
    client = AsyncClient("https://api.mainnet-beta.solana.com")
    kp = Keypair()
    print("KP:", kp.pubkey())
    txn = Transaction().add(
        transfer(
            TransferParams(
                from_pubkey=kp.pubkey(),
                to_pubkey=Pubkey.from_string("11111111111111111111111111111111"),
                lamports=5000
            )
        )
    )
    res = await client.get_latest_blockhash()
    print("Blockhash:", res.value.blockhash)
    await client.close()

if __name__ == "__main__":
    asyncio.run(test())
