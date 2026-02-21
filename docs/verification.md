# Verification Playbook: Leverage & PnL

This document outlines the manual verification steps to ensure the new leverage and PnL features work as expected.

## 1. Environment Setup
- Ensure Docker containers are running: `make up`
- Ensure frontend is running: `npm run dev`
- verify API is healthy: `curl http://localhost:8000/health`

## 2. Configuration Check
- Go to Settings page or `POST /config`.
- Sets `LEVERAGE_CAP` to `10`.
- Sets `MODE` to `PAPER`.

## 3. Scenario Tests

### Scenario A: Long Entry
1. Trigger a LONG signal (or wait for one).
2. Check **Positions** tab.
3. Verify:
   - **Size (Lev)** column shows quantity and `(10x)`.
   - **Margin** column matches `(Entry Price * Qty) / 10`.
   - **Unrealized PnL** updates with price.

### Scenario B: TP Hit (Long)
1. Wait for price to cross TP or manually close via `POST /close` (if endpoint available) or use `simulate_sl_tp.py`.
2. Check **Trades** tab after close.
3. Verify:
   - `Gross PnL` is approx `(Exit - Entry) * Qty`.
   - `Net PnL` is `Gross PnL - Fees`.
   - `ROI %` is `(Net PnL / Margin) * 100`.

### Scenario C: Short Entry
1. Trigger a SHORT signal.
2. Verify **Positions** tab:
   - **Margin** calculated same way `(Price * Qty) / 10`.
   - **Unrealized PnL** increases as price drops.

### Scenario D: SL Hit (Short)
1. Wait for SL hit.
2. Check **Trades** tab.
3. Verify:
   - `Gross PnL` is negative.
   - `Net PnL` is Gross - Fees.
   - `ROI %` is negative and proportional to margin.

## 4. Troubleshooting

- **Missing Data or 0s**: Ensure Backend and Frontend types match. Refresh page.
- **Wrong PnL**: Check if `LEVERAGE_CAP` was actually 10 when trade opened.
- **Connection Error**: Check if API is running and `NEXT_PUBLIC_API_BASE_URL` is set.
