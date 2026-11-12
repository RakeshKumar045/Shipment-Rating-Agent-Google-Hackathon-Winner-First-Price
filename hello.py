"""Quick local launcher for the Shipment Rating Agent Workbench (http://localhost:8080)."""

import uvicorn
from app.config import get_settings

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)
