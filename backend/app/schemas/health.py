"""
Response shapes for health / status endpoints.
"""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    environment: str


class RootResponse(BaseModel):
    message: str
    app: str
    version: str
    docs: str
