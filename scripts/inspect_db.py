import asyncio
import asyncpg
import sys
import os

# Add project root to path so imports work
sys.path.append(os.getcwd())

from app.core.config import settings

async def main():
    url = str(settings.DATABASE_URL).replace("postgresql+asyncpg", "postgresql")
    print(f"Connecting to {url}...")
    try:
        conn = await asyncpg.connect(url)
        rows = await conn.fetch("SELECT column_name, data_type, udt_name FROM information_schema.columns WHERE table_name = 'trades' OR table_name = 'fills'")
        print("--- Table Schemas ---")
        for r in rows:
            print(f"{r['column_name']}: {r['data_type']} ({r['udt_name']})")
        await conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(main())
