# Crypto Futures Trading Bot (Backend)

A production-grade, modular backend for crypto futures trading. Designed for **Binance USD-M Futures**.

## Features

- **Dual Mode**:
  - `PAPER`: Default. Safe simulation with slippage/fee modeling.
  - `LIVE`: Real-money trading on Binance Futures. Requires keys.
- **Strategy Engine**: Plugin-based. Includes "Volatility-Adjusted Trend + Pullback" strategy (v1).
- **Risk Management**:
  - Max daily drawdown protection.
  - Configurable risk per trade (default 0.5% equity).
  - Stop Loss & Take Profit logic.
- **Architecture**:
  - **FastAPI**: REST API for monitoring and control.
  - **Celery + Redis**: Distributed task queue for strategy execution loops.
  - **PostgreSQL**: Persistence for trades, positions, and market data.
  - **Docker Compose**: One-command startup.

## Prerequisities

- Docker & Docker Compose
- Python 3.11+ (for local logic dev)

## Quick Start (Paper Trading)

1. **Clone & Config**
   ```bash
   cp .env.example .env
   # By default, MODE=PAPER in .env, so no other changes needed.
   ```

2. **Start Services**
   ```bash
   make up
   # Builds images and starts: API (8000), Worker, Redis, DB (5432)
   ```

3. **Verify**
   Check logs to see the bot initializing:
   ```bash
   make logs
   ```
   Visit API Docs: [http://localhost:8000/docs](http://localhost:8000/docs)

4. **Bot Operation**
   The bot runs a loop every minute (via Celery Beat) for BTCUSDT, ETHUSDT, SOLUSDT.
   - It fetches 1h and 15m candles.
   - Runs `app/strategies/trend_pullback.py`.
   - If a signal is found -> Checks Risk -> Executes on Paper Exchange.
   - "Order Filled" logs will appear in simulated mode.

## Frontend (Dashboard)

1. **Install Dependencies**
   ```bash
   cd frontend
   npm install
   ```
2. **Setup Env**
   ```bash
   cp .env.local.example .env.local
   # Ensure NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
   ```
3. **Run Dev Server**
   ```bash
   npm run dev
   ```
   Open [http://localhost:3000](http://localhost:3000).

## Switching to LIVE Mode

> [!WARNING]
> **Real Money Risk**. Zero guarantees. Use at your own risk.

1. **Get Binance Keys**:
   - Go to Binance Futures -> API Management.
   - Create API Key & Secret.
   - Enable "Futures Trading" permissions.

2. **Update Config**:
   Edit `.env`:
   ```env
   MODE=LIVE
   BINANCE_API_KEY=your_real_key
   BINANCE_API_SECRET=your_real_secret
   # For Testnet (Optional):
   # BINANCE_BASE_URL=https://testnet.binancefuture.com
   ```

3. **Restart**:
   ```bash
   make down
   make up
   ```

## Development

### Project Structure
- `app/services/engine.py`: The main loop logic.
- `app/strategies/`: Strategies go here.
- `app/exchange/`: Adapters for Paper/Binance.
- `app/core/config.py`: Settings.

### Commands
- `make build`: Rebuild docker images.
- `make test`: Run pytest suite (inside container).
- `make shell`: Enter API container shell.
- `make db-revision msg="desc"`: Create Alembic migration.

## Warnings & Disclaimers

This software is for educational purposes. 
- **Slippage**: Paper trading simulates slippage but cannot perfectly mimic live liquidity gaps.
- **Latency**: Live execution depends on network speed to Binance servers.
- **Liquidation**: Futures trading involves high risk of liquidation. Set `LEVERAGE_CAP` conservatively.
