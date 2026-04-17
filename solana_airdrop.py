import asyncio
import logging
from solana.rpc.async_api import AsyncClient
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solana.transaction import Transaction
from solders.system_program import transfer, TransferParams
from solders.transaction import VersionedTransaction
from solders.message import MessageV0

import config
from telegram import Update
from telegram.ext import ContextTypes, CommandHandler

logger = logging.getLogger(__name__)

class SolanaAirdropManager:
    def __init__(self):
        self.client = AsyncClient(config.SOLANA_RPC_URL)
        self.keypair = None
        self.is_configured = False
        if config.SOL_PRIVATE_KEY:
            self.update_private_key(config.SOL_PRIVATE_KEY)

    def update_private_key(self, private_key: str) -> bool:
        try:
            # Try parsing base58
            self.keypair = Keypair.from_base58_string(private_key)
            self.is_configured = True
            return True
        except Exception as e:
            logger.error(f"Failed to update SOL private key: {e}")
            self.keypair = None
            self.is_configured = False
            return False

    async def send_test_airdrop(self, address: str) -> tuple[bool, str]:
        if not self.is_configured:
            return False, "Solana AirdropManager not configured."
            
        try:
            to_pubkey = Pubkey.from_string(address)
        except Exception as e:
            return False, f"Invalid address: {e}"

        lamports = 5000
        try:
            resp = await self.client.get_latest_blockhash()
            recent_blockhash = resp.value.blockhash

            instruction = transfer(
                TransferParams(
                    from_pubkey=self.keypair.pubkey(),
                    to_pubkey=to_pubkey,
                    lamports=lamports
                )
            )
            
            message = MessageV0.try_compile(
                self.keypair.pubkey(),
                [instruction],
                [],
                recent_blockhash,
            )

            txn = VersionedTransaction(message, [self.keypair])
            sent = await self.client.send_transaction(txn)
            
            return True, str(sent.value)
        except Exception as e:
            logger.error(f"Test Airdrop failed: {e}")
            return False, str(e)

solana_airdrop_manager = SolanaAirdropManager()

def is_admin(update: Update) -> bool:
    if not config.ADMIN_IDS:
        return False
    return update.effective_user.id in config.ADMIN_IDS

async def cmd_change_pk_sol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await update.message.reply_text("⛔ Access denied. Admin only command.")
        return
        
    if not context.args:
        await update.message.reply_text("Please provide the new Solana private key (base58). Example: /change_pk_sol 5K...")
        return
        
    new_pk = context.args[0]
    
    try:
        await update.message.delete()
    except Exception:
        pass
        
    if solana_airdrop_manager.update_private_key(new_pk):
        config.SOL_PRIVATE_KEY = new_pk
        await update.message.reply_text(f"✅ Solana private key rotated successfully!\nActive sender address is now: `{solana_airdrop_manager.keypair.pubkey()}`", parse_mode="Markdown")
    else:
        await update.message.reply_text("❌ Failed to update private key. Ensure it's a valid base58 string.")

async def cmd_test_airdrop_sol(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await update.message.reply_text("⛔ Access denied. Admin only command.")
        return
        
    if not context.args:
        await update.message.reply_text("Please provide target address. Example: /test_airdrop_sol <address>")
        return
        
    address = context.args[0]
    
    if not solana_airdrop_manager.is_configured:
        await update.message.reply_text("⚠️ Solana Airdrop not configured. Set PK with /change_pk_sol first.")
        return

    msg = await update.message.reply_text("🚀 Sending test airdrop (0.000005 SOL)...")
    success, result = await solana_airdrop_manager.send_test_airdrop(address)
    
    if success:
        await msg.edit_text(f"✅ Test airdrop successful!\nTx: `{result}`", parse_mode="Markdown")
    else:
        await msg.edit_text(f"❌ Test airdrop failed:\n{result}")

change_pk_sol_handler = CommandHandler("change_pk_sol", cmd_change_pk_sol)
test_airdrop_sol_handler = CommandHandler("test_airdrop_sol", cmd_test_airdrop_sol)
