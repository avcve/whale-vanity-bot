import asyncio
import logging
from typing import List, Tuple, Dict, Any
from web3 import Web3
from web3.exceptions import Web3Exception
from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from config import ETH_RPC_URL, PRIVATE_KEY, TOKEN_ADDRESS, ADMIN_IDS
from utils import is_valid_address, short_address
from progress import ProgressMessage

logger = logging.getLogger(__name__)

# States for the ConversationHandler
WAITING_FOR_LIST = 1
WAITING_FOR_CONFIRMATION = 2

# Minimal ERC20 ABI to fetch decimals, balance, and transfer
ERC20_ABI = [
    {
        "constant": True,
        "inputs": [],
        "name": "decimals",
        "outputs": [{"name": "", "type": "uint8"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function",
    },
    {
        "constant": True,
        "inputs": [{"name": "_owner", "type": "address"}],
        "name": "balanceOf",
        "outputs": [{"name": "balance", "type": "uint256"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function",
    },
    {
        "constant": False,
        "inputs": [
            {"name": "_to", "type": "address"},
            {"name": "_value", "type": "uint256"},
        ],
        "name": "transfer",
        "outputs": [{"name": "", "type": "bool"}],
        "payable": False,
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "constant": True,
        "inputs": [],
        "name": "symbol",
        "outputs": [{"name": "", "type": "string"}],
        "payable": False,
        "stateMutability": "view",
        "type": "function",
    },
]


class AirdropManager:
    def __init__(self):
        self.w3 = Web3(Web3.HTTPProvider(ETH_RPC_URL))
        self.is_configured = bool(PRIVATE_KEY and TOKEN_ADDRESS and ETH_RPC_URL)
        
        self.account = None
        self.contract = None
        self.decimals = 18
        self.symbol = "TOKEN"

        if self.is_configured:
            try:
                self.account = self.w3.eth.account.from_key(PRIVATE_KEY)
                self.contract = self.w3.eth.contract(
                    address=Web3.to_checksum_address(TOKEN_ADDRESS), abi=ERC20_ABI
                )
                self.decimals = self.contract.functions.decimals().call()
                try:
                    self.symbol = self.contract.functions.symbol().call()
                except Exception:
                    pass
            except Exception as e:
                logger.error(f"Failed to initialize AirdropManager: {e}")
                self.is_configured = False

    def update_private_key(self, private_key: str) -> bool:
        try:
            if not private_key.startswith("0x") and len(private_key) == 64:
                private_key = "0x" + private_key
            self.account = self.w3.eth.account.from_key(private_key)
            self.is_configured = bool(self.account and TOKEN_ADDRESS and ETH_RPC_URL)
            # Re-fetch decimals and symbol just in case
            if self.contract is None and self.is_configured:
                self.contract = self.w3.eth.contract(
                    address=Web3.to_checksum_address(TOKEN_ADDRESS), abi=ERC20_ABI
                )
                self.decimals = self.contract.functions.decimals().call()
                try:
                    self.symbol = self.contract.functions.symbol().call()
                except Exception:
                    pass
            return True
        except Exception as e:
            logger.error(f"Failed to update private key: {e}")
            return False

    def get_token_balance(self) -> int:
        return self.contract.functions.balanceOf(self.account.address).call()

    def get_native_balance(self) -> int:
        return self.w3.eth.get_balance(self.account.address)

    def to_wei(self, amount: float) -> int:
        return int(amount * (10 ** self.decimals))


airdrop_manager = AirdropManager()


def is_admin(update: Update) -> bool:
    if not ADMIN_IDS:
        # If ADMIN_IDS not configured, lock it down
        return False
    return update.effective_user.id in ADMIN_IDS


async def cmd_airdrop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_admin(update):
        await update.message.reply_text("⛔ Access denied. Admin only command.")
        return ConversationHandler.END

    if not airdrop_manager.is_configured:
        await update.message.reply_text(
            "⚠️ Airdrop not configured properly. Check PRIVATE_KEY and TOKEN_ADDRESS in ENV."
        )
        return ConversationHandler.END

    instructions = (
        "💸 *Airdrop Mode*\n\n"
        "Send me the list of wallets to airdrop to.\n\n"
        "*Option 1: Fixed amount for all*\n"
        "`<amount>`\n"
        "`0x111...`\n"
        "`0x222...`\n\n"
        "*Option 2: Custom amount per wallet*\n"
        "`0x111..., 5`\n"
        "`0x222..., 10.5`\n\n"
        "Reply or type /cancel to abort."
    )
    await update.message.reply_text(instructions, parse_mode="Markdown")
    return WAITING_FOR_LIST


def parse_airdrop_list(text: str) -> Tuple[List[Dict[str, Any]], str, float]:
    """Parses text into a list of transfers. Returns (transfers, error_msg, total_amount)."""
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    if not lines:
        return [], "List is empty.", 0.0

    transfers = []
    errors = []
    seen = set()
    total_amount = 0.0

    # Check if first line is a single number (Option 1)
    fixed_amount = None
    first_line_parts = lines[0].split(',')
    if len(first_line_parts) == 1 and not lines[0].startswith('0x'):
        try:
            fixed_amount = float(lines[0])
            if fixed_amount <= 0:
                raise ValueError
            lines = lines[1:] # Consume first line
        except ValueError:
            pass # Fallback to parsing line by line normally

    for idx, line in enumerate(lines):
        line_num = idx + (2 if fixed_amount else 1)
        
        parts = [p.strip() for p in line.split(',') if p.strip()]
        
        if len(parts) == 2:
            address, amount_str = parts[0], parts[1]
        elif len(parts) == 1 and fixed_amount is not None:
            address, amount_str = parts[0], str(fixed_amount)
        else:
            errors.append(f"Line {line_num}: Invalid format.")
            continue

        if not is_valid_address(address):
            errors.append(f"Line {line_num}: Invalid EVM address ({address}).")
            continue

        address = Web3.to_checksum_address(address)

        if address in seen:
            errors.append(f"Line {line_num}: Duplicate address ({address}).")
            continue

        try:
            amount = float(amount_str)
            if amount <= 0:
                raise ValueError
        except ValueError:
            errors.append(f"Line {line_num}: Invalid amount ({amount_str}).")
            continue

        seen.add(address)
        total_amount += amount
        transfers.append({
            "address": address,
            "amount": amount,
            "wei": airdrop_manager.to_wei(amount)
        })

    error_msg = "\n".join(errors) if errors else ""
    return transfers, error_msg, total_amount


async def receive_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    transfers, error_msg, total_amount = parse_airdrop_list(text)

    if error_msg:
        await update.message.reply_text(f"❌ *Errors found in list:*\n{error_msg}\n\nPlease fix and resend, or /cancel.", parse_mode="Markdown")
        return WAITING_FOR_LIST

    if not transfers:
        await update.message.reply_text("List parsed, but no valid transfers found. Resend or /cancel.")
        return WAITING_FOR_LIST

    # Check balances pre-flight
    try:
        current_token_bal = airdrop_manager.get_token_balance()
        native_gas_bal = airdrop_manager.get_native_balance()
        required_token_wei = airdrop_manager.to_wei(total_amount)

        if current_token_bal < required_token_wei:
            await update.message.reply_text(
                f"❌ *Insufficient Token Balance*\n"
                f"You need: {total_amount} {airdrop_manager.symbol}\n"
                f"You have: {current_token_bal / (10**airdrop_manager.decimals)} {airdrop_manager.symbol}\n\n"
                "Please fund the admin wallet, and retry or /cancel.",
                parse_mode="Markdown"
            )
            return WAITING_FOR_LIST
            
        if native_gas_bal == 0:
            await update.message.reply_text(
                "❌ *Insufficient Native Balance (Gas)*\nThe admin wallet has 0 native gas tokens.",
                parse_mode="Markdown"
            )
            return WAITING_FOR_LIST
            
    except Exception as e:
        logger.error(f"Balance check failed: {e}")
        await update.message.reply_text("⚠️ Could not verify wallet balances. RPC issue? Resend list to try again.")
        return WAITING_FOR_LIST

    # Stash transfers
    context.user_data['airdrop_transfers'] = transfers
    context.user_data['airdrop_total'] = total_amount

    preview = (
        f"✅ *Airdrop Preview*\n\n"
        f"Token: `{airdrop_manager.symbol}` (*{airdrop_manager.decimals} decimals*)\n"
        f"Sender: `{airdrop_manager.account.address}`\n"
        f"Recipients: *{len(transfers)}*\n"
        f"Total tokens needed: *{total_amount}*\n\n"
        f"Reply with `CONFIRM` to proceed, or /cancel to abort."
    )

    await update.message.reply_text(preview, parse_mode="Markdown")
    return WAITING_FOR_CONFIRMATION


async def execute_transfer(transfer: Dict[str, Any], nonce: int) -> Tuple[bool, str]:
    """Helper to execute single web3 transfer."""
    try:
        tx = airdrop_manager.contract.functions.transfer(
            transfer["address"], 
            transfer["wei"]
        ).build_transaction({
            'from': airdrop_manager.account.address,
            'nonce': nonce,
            # Let Web3 estimate gas limits and prices natively
        })

        signed_tx = airdrop_manager.w3.eth.account.sign_transaction(tx, private_key=PRIVATE_KEY)
        tx_hash = airdrop_manager.w3.eth.send_raw_transaction(signed_tx.rawTransaction)
        
        # Wait for receipt to guarantee sequencing and non-failures
        receipt = airdrop_manager.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
        
        if receipt.status == 1:
            return True, tx_hash.hex()
        else:
            return False, f"Reverted ({tx_hash.hex()})"
            
    except Exception as e:
        logger.error(f"Transfer error to {transfer['address']}: {e}")
        return False, str(e)


async def receive_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().upper()
    
    if text != "CONFIRM":
        await update.message.reply_text("Not confirmed. You can type `CONFIRM` or /cancel.", parse_mode="Markdown")
        return WAITING_FOR_CONFIRMATION

    transfers = context.user_data.get('airdrop_transfers', [])
    total_amount = context.user_data.get('airdrop_total', 0)
    
    if not transfers:
        await update.message.reply_text("Lost context state. Please start over with /airdrop.")
        return ConversationHandler.END

    status_msg = await update.message.reply_text("🚀 Starting airdrop sequence...")
    pm = ProgressMessage(status_msg, "🚀 Starting airdrop sequence...")
    pm.start()
    
    successful = []
    failed = []
    
    try:
        # Get starting nonce
        nonce = airdrop_manager.w3.eth.get_transaction_count(airdrop_manager.account.address)
        
        for i, tx_req in enumerate(transfers):
            # Throttle edit requests
            if i % 3 == 0 or i == 0:
                pm.update_text(f"🚀 Sending {i + 1}/{len(transfers)}...")
                
            success, result_str = await execute_transfer(tx_req, nonce)
            
            if success:
                successful.append({"address": tx_req["address"], "amount": tx_req["amount"], "hash": result_str})
                nonce += 1 # advance nonce on success
            else:
                failed.append({"address": tx_req["address"], "error": result_str})
                # if failed to submit, nonce usually doesn't increase, assuming subsequent will try same nonce.
                
    except Exception as e:
        logger.error(f"Unhandled airdrop exception: {e}")
        failed.append({"address": "FATAL", "error": f"Stopped randomly: {e}"})

    await pm.stop()
    
    try:
        await status_msg.delete()
    except Exception:
        pass

    # Summary
    summary_lines = [
        "🎉 *Airdrop Complete*" if not failed else "⚠️ *Airdrop Finished with Errors*",
        f"\nTotal wallets: {len(transfers)}",
        f"Successful: {len(successful)}",
        f"Failed: {len(failed)}\n",
    ]
    
    if successful:
        summary_lines.append("*Tx Hashes:*")
        for idx, s in enumerate(successful[:20]):
            summary_lines.append(f"{idx+1}. [{s['amount']}] `{short_address(s['address'])}`: `{s['hash']}`")
            
        if len(successful) > 20:
            summary_lines.append(f"... and {len(successful)-20} more.")
            
    if failed:
        summary_lines.append("\n*Failures:*")
        for f in failed[:10]:
            summary_lines.append(f"`{f['address']}`: {f['error']}")
            
    final_text = "\n".join(summary_lines)
    
    # Send as new message because edit limit might be hit
    await update.message.reply_text(final_text[-4000:], parse_mode="Markdown")
    
    # Cleanup state
    context.user_data.pop('airdrop_transfers', None)
    context.user_data.pop('airdrop_total', None)

    return ConversationHandler.END


async def cancel_airdrop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop('airdrop_transfers', None)
    context.user_data.pop('airdrop_total', None)
    await update.message.reply_text("Airdrop cancelled.")
    return ConversationHandler.END


async def cmd_change_pk(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update):
        await update.message.reply_text("⛔ Access denied. Admin only command.")
        return
        
    if not context.args:
        await update.message.reply_text("Please provide the new private key. Example: /change_pk 0xabc...")
        return
        
    new_pk = context.args[0]
    
    # Attempt to delete the message with the plain text private key for security
    try:
        await update.message.delete()
    except Exception:
        pass
        
    if airdrop_manager.update_private_key(new_pk):
        global PRIVATE_KEY
        PRIVATE_KEY = new_pk # Update internal ref for signing
        await update.message.reply_text(f"✅ Private key rotated successfully!\nActive sender address is now: `{airdrop_manager.account.address}`", parse_mode="Markdown")
    else:
        await update.message.reply_text("❌ Failed to update private key. Ensure it's a valid 64-character hex string.")


# Build the conversation handler
airdrop_conv_handler = ConversationHandler(
    entry_points=[CommandHandler("airdrop", cmd_airdrop), CommandHandler("airdrop_custom", cmd_airdrop)],
    states={
        WAITING_FOR_LIST: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_list)],
        WAITING_FOR_CONFIRMATION: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_confirmation)],
    },
    fallbacks=[CommandHandler("cancel", cancel_airdrop)],
)

change_pk_handler = CommandHandler("change_pk", cmd_change_pk)
