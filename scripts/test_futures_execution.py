import asyncio
import sys
import os

# Ensure app is in path
sys.path.append("/app")

from app.services.risk_manager import RiskManager
from app.core.config import settings, AppMode
from app.db.session import AsyncSessionLocal
from sqlalchemy import text

# Mock Settings for Testing
settings.MODE = AppMode.PAPER
settings.RISK_PER_TRADE_PCT = 1.0  # 1% Risk per trade
settings.LEVERAGE_CAP = 5           # Max 5x Leverage

async def test_futures_execution():
    print("\n=== Futures Execution Verification ===")
    print(f"Account Balance: $10,000")
    print(f"Risk per Trade: {settings.RISK_PER_TRADE_PCT}% ($100)")
    print(f"Max Leverage: {settings.LEVERAGE_CAP}x")
    
    account_balance = 10000.0
    
    async with AsyncSessionLocal() as db:
        risk_manager = RiskManager(db)
        
        # --- Test Case 1: Normal Sizing (Low Leverage) ---
        print("\n[Test 1] Normal Sizing (Target: ~0.2x Leverage)")
        entry_price = 100.0
        stop_loss = 95.0
        
        # Risk per unit = |100 - 95| = $5
        # Allowed Risk = $100
        # Expected Units = 100 / 5 = 20
        # Notional = 20 * 100 = $2000 (0.2x of $10k) -> OK (Under 5x)
        
        qty = risk_manager.calculate_position_size(account_balance, entry_price, stop_loss)
        print(f"Entry: {entry_price}, SL: {stop_loss} (Risk Dist: $5)")
        print(f"Calculated Qty: {qty}")
        
        if qty == 20.0:
            print("SUCCESS: Qty matches expected (20.0)")
        else:
            print(f"FAILURE: Expected 20.0, got {qty}")

        # --- Test Case 2: High Leverage (Capped) ---
        print("\n[Test 2] High Leverage Request (Target: 10x, Cap: 5x)")
        entry_price = 100.0
        stop_loss = 99.90
        
        # Risk per unit = |100 - 99.90| = $0.10
        # Allowed Risk = $100
        # Theoretical Units = 100 / 0.10 = 1000
        # Theoretical Notional = 1000 * 100 = $100,000 (10x of $10k)
        # CAP CHECK: Max Notional = $10,000 * 5 = $50,000
        # Capped Units = 50,000 / 100 = 500
        
        qty_capped = risk_manager.calculate_position_size(account_balance, entry_price, stop_loss)
        print(f"Entry: {entry_price}, SL: {stop_loss} (Risk Dist: $0.10)")
        print(f"Calculated Qty: {qty_capped}")
        
        if qty_capped == 500.0:
             print("SUCCESS: Qty capped correctly (500.0)")
        else:
             print(f"FAILURE: Expected 500.0, got {qty_capped}")

if __name__ == "__main__":
    asyncio.run(test_futures_execution())
