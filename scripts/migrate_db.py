import asyncio
from sqlalchemy import text
from app.db.session import engine
from app.core.config import settings

async def migrate():
    async with engine.begin() as conn:
        print("Migrating DB schemas...")
        
        fills_exists = False
        trades_exists = False
        
        # 0. Check if 'fills' exists. if not, and 'trades' exists, rename trades -> fills
        # This assumes 'trades' was the old table.
        try:
             # Check if fills exists (PostgreSQL syntax)
            result = await conn.execute(text("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'fills');"))
            fills_exists = result.scalar()
            
            result = await conn.execute(text("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'trades');"))
            trades_exists = result.scalar()
            
            if not fills_exists and trades_exists:
                print("Renaming 'trades' to 'fills'...")
                await conn.execute(text("ALTER TABLE trades RENAME TO fills;"))
                # Re-check
                fills_exists = True
                trades_exists = False
                
        except Exception as e:
            print(f"Error checking/renaming tables: {e}")
            # If checking fails, we might assume default state or error out. 
            # In this case, if fills_exists is False, we might try to create/alter below but it might fail if table doesn't exist.
            
        # 1. Update Fills table (old trades) (if it exists)
        if fills_exists:
            print("Updating 'fills' table...")
            try:
                await conn.execute(text("ALTER TABLE fills ADD COLUMN IF NOT EXISTS kind VARCHAR DEFAULT 'OPEN';"))
                await conn.execute(text("ALTER TABLE fills ADD COLUMN IF NOT EXISTS reason VARCHAR;"))
                await conn.execute(text("ALTER TABLE fills ADD COLUMN IF NOT EXISTS trade_id INTEGER;"))
                await conn.execute(text("ALTER TABLE fills ADD COLUMN IF NOT EXISTS fee FLOAT DEFAULT 0.0;"))
            except Exception as e:
                print(f"Error altering fills: {e}")

        # 2. Create Lifecycle Trades table
        print("Ensuring 'trades' (lifecycle) table...")
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS trades (
                id SERIAL PRIMARY KEY,
                symbol VARCHAR,
                side VARCHAR,
                qty FLOAT,
                entry_price FLOAT,
                exit_price FLOAT,
                realized_pnl FLOAT,
                total_fees FLOAT DEFAULT 0.0,
                status VARCHAR DEFAULT 'OPEN',
                exit_reason VARCHAR,
                opened_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                closed_at TIMESTAMP,
                mode VARCHAR DEFAULT 'PAPER',
                strategy VARCHAR,
                position_id INTEGER,
                FOREIGN KEY(position_id) REFERENCES positions(id)
            );
        """))
        
        # 3. Update Positions table
        print("Updating 'positions' table...")
        try:
            await conn.execute(text("ALTER TABLE positions ADD COLUMN IF NOT EXISTS pnl FLOAT DEFAULT 0.0;"))
            await conn.execute(text("ALTER TABLE positions ADD COLUMN IF NOT EXISTS closed_at TIMESTAMP;"))
        except Exception as e:
            print(f"Error altering positions: {e}")
            
        print("Migration complete.")

if __name__ == "__main__":
    asyncio.run(migrate())
