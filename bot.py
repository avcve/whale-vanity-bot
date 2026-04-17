from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from config import TELEGRAM_BOT_TOKEN, MIN_WHALE_ETH, SCAN_MINUTES
from scanner import WhaleScanner
from utils import format_ts, short_address, is_valid_address
from etherscan import get_contract_name
from config import DEEP_SCAN_TX_LIMIT, TOP_COUNTERPARTIES_LIMIT, MIN_WHALE_ETH
from airdrop import airdrop_conv_handler, change_pk_handler
from solana_airdrop import change_pk_sol_handler, test_airdrop_sol_handler
from solana_scanner import solana_scanner
from progress import ProgressMessage
import logging
import asyncio
import os
import subprocess
import aiohttp

async def get_jup_price(mint: str) -> float:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://api.jup.ag/price/v2?ids={mint}") as resp:
                data = await resp.json()
                if 'data' in data and mint in data['data'] and data['data'][mint]:
                    return float(data['data'][mint].get('price', 0.0))
    except Exception as e:
        pass
    return 0.0

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)

scanner = WhaleScanner()


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Whale bot is running.\n\n"
        "Commands:\n"
        "/scan - scan recent whale ETH transfers\n"
        "/scan <min_eth> - scan with custom ETH threshold\n"
        "/scan_sol - scan recent whale Solana transfers\n"
        "/scan_sol <min_sol> - scan with custom SOL/SPL threshold\n"
        "/deep <address> - deep scan an ETH wallet's counterparties\n"
        "/deep_sol <address> - deep scan a SOL wallet's counterparties\n"
        "/deep_in /deep_out /deep_in_sol /deep_out_sol variants supported\n"
        "/airdrop - batch send evm tokens to multiple wallets (admin)\n"
        "/airdrop_custom - batch send amounts to multiple wallets (admin)\n"
        "/change_pk <private_key> - update admin sender private key (admin)\n"
        "/change_pk_sol <private_key> - update solana admin private key (admin)\n"
        "/test_airdrop_sol <address> - send test airdrop on solana (admin)\n"
        "/vanity <prefix> [suffix] - generate vanity address (Node.js CPU)\n"
        "/vanity_rust <prefix> [suffix] - generate vanity address (Rust GPU)\n"
        "/vanity_solana <prefix> [suffix] - generate vanity address (Solana Rust)\n"
        "/help - show all commands and features\n"
        "/ping - check bot status"
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "🤖 *Ethereum & Solana Whale Bot*\n\n"
        "*ETH Functions:*\n"
        "/scan [min_eth] - Scan recent transactions for whales\n"
        "/deep <address> - Analyze top counterparties (in & out)\n"
        "/deep_in | /deep_out - Analyze senders/receivers\n\n"
        "*SOL Functions:*\n"
        "/scan_sol [min_sol] - Scan recent Solana large txs\n"
        "/deep_sol <address> - Analyze top Solana counterparties\n"
        "/deep_in_sol | /deep_out_sol - Analyze SOL senders/receivers\n\n"
        "💸 *Airdrop Tool (Admin):*\n"
        "/airdrop - Send fixed amount of token to list of addresses\n"
        "/airdrop_custom - Send varying amounts of token to list of addresses\n"
        "/change_pk <0x...> - Swap admin private key\n"
        "/change_pk_sol <base58> - Swap solana admin private key\n"
        "/test_airdrop_sol <address> - Send 0.000005 SOL test airdrop\n\n"
        "*Vanity Generator:*\n"
        "/vanity <prefix> [suffix] - Generate vanity address (Node.js CPU)\n"
        "/vanity_rust <prefix> [suffix] - Generate vanity address (Rust GPU)\n"
        "/vanity_solana <prefix> [suffix] - Generate vanity address (Solana Rust)\n\n"
        "*Utils:*\n"
        "/ping - Check bot & RPC status\n"
        "/help - Show this help message"
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")


async def ping(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await scanner.is_ready():
        await update.message.reply_text("Bot is online and RPC is connected.")
    else:
        await update.message.reply_text("Bot is online but RPC is not connected.")


async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    min_eth = MIN_WHALE_ETH
    if context.args:
        try:
            min_eth = float(context.args[0])
        except ValueError:
            await update.message.reply_text("Invalid amount. Example: /scan 50")
            return

    msg = await update.message.reply_text(
        f"Scanning the last {SCAN_MINUTES} minutes for ETH transfers >= {min_eth} ETH..."
    )
    pm = ProgressMessage(msg, msg.text)
    pm.start()

    try:
        transfers = await scanner.scan_recent_eth_transfers(min_eth=min_eth, minutes=SCAN_MINUTES)
    except Exception as e:
        await pm.stop()
        await msg.edit_text(f"Scan failed: {e}")
        return

    await pm.stop()
    if not transfers:
        await msg.edit_text("No whale-sized transfers found.")
        return

    lines = [f"Whale Transfers — Last {SCAN_MINUTES} Minutes\n"]
    for tx in transfers[:10]:
        to_address = tx["to"]
        to_label = "contract creation"
        to_short = "Contract"
        if to_address:
            to_short = short_address(to_address)
            to_label = to_address
            contract_name = await get_contract_name(to_address)
            if contract_name:
                to_label += f" ({contract_name})"
                to_short += f" ({contract_name})"
                
        tx_type = tx.get("type", "ETH")
        from_addr = tx['from']
        from_short = short_address(from_addr)
        
        lines.append(
            f"[{tx_type}] {from_short} -> {to_short}\n"
            f"From: {from_addr}\n"
            f"To: {to_label}\n"
            f"{tx['eth']:.4f} {tx_type}\n"
            f"Block: {tx['block']} | Time: {format_ts(tx['timestamp'])}\n"
            f"Tx: {tx['hash']}\n"
        )

    if len(transfers) > 10:
        lines.append(f"...and {len(transfers) - 10} more transfers.")

    await msg.edit_text("\n".join(lines))


async def scan_sol(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from config import MIN_WHALE_SOL
    min_sol = MIN_WHALE_SOL
    if context.args:
        try:
            min_sol = float(context.args[0])
        except ValueError:
            await update.message.reply_text("Invalid amount. Example: /scan_sol 500")
            return

    msg = await update.message.reply_text(f"Scanning recent Solana blocks for massive transfers >= {min_sol} SOL/SPL...")
    pm = ProgressMessage(msg, msg.text)
    pm.start()

    try:
        transfers = await solana_scanner.scan_recent_sol_transfers(min_sol=min_sol, minutes=1)
    except Exception as e:
        await pm.stop()
        await msg.edit_text(f"Scan failed: {e}")
        return

    await pm.stop()
    if not transfers:
        await msg.edit_text("No whale-sized Solana transfers found in recent blocks.")
        return

    # Fetch SOL price
    sol_price = await get_jup_price("So11111111111111111111111111111111111111112")

    lines = ["💎 Solana Whale Transfers — Recent Blocks 💎\n"]
    for tx in transfers[:10]:
        val_usd_str = ""
        amt_float = float(tx['amt'])
        if tx['type'] == 'SOL' and sol_price > 0:
            val_usd_str = f" (~${(amt_float * sol_price):,.2f})"
        elif tx['type'] in ['USDC', 'USDT']:
            val_usd_str = f" (~${amt_float:,.2f})"
            
        from_str = str(tx.get('from', 'Unknown'))
        to_str = str(tx.get('to', 'Unknown'))
        from_short = short_address(from_str)
        to_short = short_address(to_str)
        
        lines.append(
            f"[{tx['type']}] {from_short} -> {to_short}\n"
            f"From: {from_str}\n"
            f"To: {to_str}\n"
            f"Amount: {amt_float:,.2f} {tx['type']}{val_usd_str}\n"
            f"Block: {tx['block']} | Time: {format_ts(tx['timestamp'])}\n"
            f"Tx: {tx['hash']}\n"
        )

    if len(transfers) > 10:
        lines.append(f"...and {len(transfers) - 10} more transfers.")

    await msg.edit_text("\n".join(lines))


async def _handle_deep_sol(update: Update, context: ContextTypes.DEFAULT_TYPE, direction: str):
    if not context.args:
        cmd = "/deep_sol" if direction == "both" else f"/deep_{direction}_sol"
        await update.message.reply_text(f"Please provide an address. Example: {cmd} ADDr...")
        return
        
    address = context.args[0]
        
    msg = await update.message.reply_text(f"Scanning deep Solana counterparties for {short_address(address)} (Direction: {direction})...")
    pm = ProgressMessage(msg, msg.text)
    pm.start()
    
    try:
        results = await solana_scanner.deep_scan_wallet_sol(address, tx_limit=DEEP_SCAN_TX_LIMIT, direction=direction)
    except Exception as e:
        await pm.stop()
        await msg.edit_text(f"Deep scan sol failed: {e}")
        return
        
    await pm.stop()
    if not results:
        await msg.edit_text("No significant counterparties found on Solana.")
        return
        
    lines = [f"Top {TOP_COUNTERPARTIES_LIMIT} Solana Counterparties ({direction}) for {address}:\n"]
    for idx, r in enumerate(results[:TOP_COUNTERPARTIES_LIMIT]):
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
        
        lines.append(f"{idx+1}. {peer_addr}")
        lines.append(f"   Sent: {sent_str} | Received: {recv_str}")
        lines.append(f"   Txs (matched): {r['tx_count']}\n")
        
    await msg.edit_text("\n".join(lines))

async def deep_sol(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _handle_deep_sol(update, context, "both")

async def deep_in_sol(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _handle_deep_sol(update, context, "in")

async def deep_out_sol(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _handle_deep_sol(update, context, "out")


async def _handle_deep(update: Update, context: ContextTypes.DEFAULT_TYPE, direction: str):
    if not context.args:
        cmd = "/deep" if direction == "both" else f"/deep_{direction}"
        await update.message.reply_text(f"Please provide an address. Example: {cmd} 0xABC...")
        return
        
    address = context.args[0]
    if not is_valid_address(address):
        await update.message.reply_text("Invalid Ethereum address.")
        return
        
    msg = await update.message.reply_text(f"Scanning deep counterparties for {address} (Direction: {direction})...")
    pm = ProgressMessage(msg, msg.text)
    pm.start()
    
    try:
        results = await scanner.deep_scan_wallet(address, tx_limit=DEEP_SCAN_TX_LIMIT, direction=direction)
    except Exception as e:
        await pm.stop()
        await msg.edit_text(f"Deep scan failed: {e}")
        return
        
    await pm.stop()
    if not results:
        await msg.edit_text("No significant counterparties found.")
        return
        
    lines = [f"Top {TOP_COUNTERPARTIES_LIMIT} Counterparties ({direction}) for {address}:\n"]
    for idx, r in enumerate(results[:TOP_COUNTERPARTIES_LIMIT]):
        peer_addr = r['address']
        contract_name = await get_contract_name(peer_addr)
        label = f" ({contract_name})" if contract_name else ""
        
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
        
        lines.append(f"{idx+1}. {peer_addr}{label}")
        lines.append(f"   Sent: {sent_str} | Received: {recv_str}")
        lines.append(f"   Txs: {r['tx_count']} | Last Seen: {format_ts(r['last_seen'])}\n")
        
    await msg.edit_text("\n".join(lines))


async def deep(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _handle_deep(update, context, "both")


async def deep_in(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _handle_deep(update, context, "in")


async def deep_out(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _handle_deep(update, context, "out")


async def stream_vanity_output(msg, process, timeout=1800.0):
    import time
    from telegram.error import TelegramError
    
    last_edit = time.time()
    current_status = msg.text + "\n\n"
    buffer = b""
    final_output = ""
    
    async def read_stream():
        nonlocal buffer, final_output, last_edit
        while True:
            chunk = await process.stdout.read(128)
            if not chunk:
                break
            buffer += chunk
            text = buffer.decode('utf-8', errors='replace')
            final_output += text
            buffer = b""
            
            lines = text.replace('\r', '\n').split('\n')
            latest = next((l for l in reversed(lines) if l.strip()), None)
            
            if latest and ("Rate" in latest or "Attempts" in latest):
                if time.time() - last_edit > 3.0:
                    try:
                        await msg.edit_text(current_status + "`" + latest.strip() + "`", parse_mode="Markdown")
                        last_edit = time.time()
                    except TelegramError:
                        pass
                        
    try:
        await asyncio.wait_for(read_stream(), timeout=timeout)
        await process.wait()
    except asyncio.TimeoutError:
        process.kill()
        raise
        
    return final_output


def parse_vanity_args(args):
    if not args:
        return "", ""
    arg0 = args[0]
    arg1 = args[1] if len(args) > 1 else ""
    
    if len(arg0) > 20 and arg1.isdigit():
        n = int(arg1)
        if 0 < n < len(arg0):
            # If the address starts with 0x (Ethereum) strip it for the slice math to be precise mapping
            if arg0.startswith("0x"):
                arg0 = arg0[2:]
            
            return arg0[:n], arg0[-n:]
            
    return arg0, arg1


async def vanity(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Please provide a prefix. Example: /vanity 13d OR /vanity <Address> 2")
        return
        
    prefix, suffix = parse_vanity_args(context.args)
    
    msg = await update.message.reply_text(f"Starting Node.js Vanity Generator for prefix '{prefix}' and suffix '{suffix}'...\nThis might take a while.")
    
    try:
        process = await asyncio.create_subprocess_exec(
            "node", "index.js", prefix, suffix,
            cwd="/home/doom/whale-vanity-bot/vanity-gen",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        
        output = await stream_vanity_output(msg, process)
        stderr_bytes = await process.stderr.read()
        
        if output:
            if "MATCH FOUND!" in output:
                res = output[output.find("MATCH FOUND!"):]
                await msg.reply_text(res[-4000:])
            else:
                await msg.reply_text(f"Completed with output:\n{output[-4000:]}")
        else:
            await msg.reply_text(f"No output. Stderr: {stderr_bytes.decode('utf-8')}")
            
    except asyncio.TimeoutError:
        await msg.reply_text("Process timed out after 30 minutes.")
    except Exception as e:
        await msg.reply_text(f"Failed to run generator: {e}")


async def vanity_rust(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Please provide a prefix. Example: /vanity_rust 13d OR /vanity_rust <Address> 2")
        return
        
    prefix, suffix = parse_vanity_args(context.args)
    
    msg = await update.message.reply_text(f"Starting Rust GPU Vanity Generator for prefix '{prefix}' and suffix '{suffix}'...")
    
    try:
        process = await asyncio.create_subprocess_exec(
            "cargo", "run", "--release", "--", "--prefix", prefix, "--suffix", suffix,
            cwd="/home/doom/whale-vanity-bot/vanity-rust",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        
        output = await stream_vanity_output(msg, process)
        stderr_bytes = await process.stderr.read()
        
        if output and "MATCH FOUND!" in output:
            res = output[output.find("MATCH FOUND!"):]
            await msg.reply_text(res[-4000:])
        else:
            err = stderr_bytes.decode('utf-8')
            combined = f"Output:\n{output}\nErr:\n{err}"
            await msg.reply_text(combined[-4000:])
            
    except asyncio.TimeoutError:
        await msg.reply_text("Process timed out after 30 minutes.")
    except Exception as e:
        await msg.reply_text(f"Failed to run rust generator: {e}")


async def vanity_solana(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Please provide a prefix. Example: /vanity_solana A9 OR /vanity_solana <Address> 2")
        return
        
    prefix, suffix = parse_vanity_args(context.args)
    
    msg = await update.message.reply_text(f"Starting Solana Rust Vanity Generator for prefix '{prefix}' and suffix '{suffix}'...")
    
    try:
        # Build args based on inputs to not pass empty flags
        args = ["cargo", "run", "--release", "--", "-v"]
        if prefix:
            args.extend(["--prefix", prefix])
        if suffix:
            args.extend(["--suffix", suffix])

        process = await asyncio.create_subprocess_exec(
            *args,
            cwd="/home/doom/whale-vanity-bot/vanity-solana-rust",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )
        
        output = await stream_vanity_output(msg, process)
        stderr_bytes = await process.stderr.read()
        
        if output and "MATCH FOUND!" in output:
            res = output[output.find("MATCH FOUND!"):]
            await msg.reply_text(res[-4000:])
        else:
            err = stderr_bytes.decode('utf-8')
            combined = f"Output:\n{output}\nErr:\n{err}"
            await msg.reply_text(combined[-4000:])
            
    except asyncio.TimeoutError:
        await msg.reply_text("Process timed out after 30 minutes.")
    except Exception as e:
        await msg.reply_text(f"Failed to run solana generator: {e}")


from telegram.request import HTTPXRequest

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    from telegram.error import NetworkError, TimedOut
    if isinstance(context.error, (NetworkError, TimedOut)):
        logging.warning(f"Telegram network error occurred: {context.error}")
    else:
        logging.error(f"Exception while handling an update: {context.error}")

def main():
    req = HTTPXRequest(connection_pool_size=8, connect_timeout=40.0, read_timeout=40.0)
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).request(req).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("ping", ping))
    app.add_handler(CommandHandler("scan", scan))
    app.add_handler(CommandHandler("scan_sol", scan_sol))
    app.add_handler(CommandHandler("deep", deep))
    app.add_handler(CommandHandler("deep_in", deep_in))
    app.add_handler(CommandHandler("deep_out", deep_out))
    app.add_handler(CommandHandler("deep_sol", deep_sol))
    app.add_handler(CommandHandler("deep_in_sol", deep_in_sol))
    app.add_handler(CommandHandler("deep_out_sol", deep_out_sol))
    app.add_handler(airdrop_conv_handler)
    app.add_handler(change_pk_handler)
    app.add_handler(change_pk_sol_handler)
    app.add_handler(test_airdrop_sol_handler)
    app.add_handler(CommandHandler("vanity", vanity))
    app.add_handler(CommandHandler("vanity_rust", vanity_rust))
    app.add_handler(CommandHandler("vanity_solana", vanity_solana))
    
    app.add_error_handler(error_handler)
    
    print("Bot is up and running! Press Ctrl+C to stop.")
    app.run_polling()


if __name__ == "__main__":
    main()
