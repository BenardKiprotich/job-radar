from pydantic import BaseModel, Field


class HealthOut(BaseModel):
    status: str = Field(description="Always 'ok' while the process is up.", examples=["ok"])


class ReadinessOut(BaseModel):
    status: str = Field(description="'ready' when dependencies are reachable.", examples=["ready"])
    database: str = Field(description="Result of the database connectivity check.", examples=["ok"])
