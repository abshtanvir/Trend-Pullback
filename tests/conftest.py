
import pytest
from unittest.mock import AsyncMock, MagicMock
from sqlalchemy.ext.asyncio import AsyncSession
import sys

# Mock pandas_ta globally
sys.modules["pandas_ta"] = MagicMock()

@pytest.fixture
def mock_db_session():
    mock_session = AsyncMock(spec=AsyncSession)
    # Setup commit/refresh to be awaitable
    mock_session.commit.return_value = None
    mock_session.refresh.return_value = None
    # Explicitly set execute return value to MagicMock to avoid ambiguity
    mock_session.execute.return_value = MagicMock()
    return mock_session
