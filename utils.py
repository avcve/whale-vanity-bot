from datetime import datetime, timezone
from web3 import Web3

def is_valid_address(address: str) -> bool:
    return Web3.is_address(address)

def wei_to_eth(wei_value: int) -> float:
    return wei_value / 10**18


def short_address(address: str) -> str:
    if not address or len(address) < 10:
        return address
    return f"{address[:6]}...{address[-4:]}"


def utc_now():
    return datetime.now(timezone.utc)


def format_ts(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
