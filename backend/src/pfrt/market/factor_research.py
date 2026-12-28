"""Authenticated, bounded experimental research endpoints."""
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from pfrt.datasets.factor_research import FactorCatalog, StrategyCatalog, dispatch


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evaluate(Request):
    operation: str
    arguments: dict


class SaveStrategy(Request):
    declaration: dict
    expected_version: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class SaveFactor(Request):
    definition: dict
    expected_version: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


def install(app, work, preferences):
    catalog = StrategyCatalog(preferences)
    factors = FactorCatalog(preferences)

    @app.post("/api/v1/factor-research/evaluate")
    async def evaluate(body: Evaluate):
        return await work(lambda: dispatch(body.model_dump()))

    @app.get("/api/v1/factor-research/factors")
    async def list_factors():
        return await work(lambda: {"factors": factors.list()})

    @app.get("/api/v1/factor-research/factors/{version}")
    async def get_factor(version: str):
        return await work(lambda: factors.get(version))

    @app.post("/api/v1/factor-research/factors")
    async def save_factor(body: SaveFactor):
        return await work(lambda: factors.save(body.definition, body.expected_version))

    @app.get("/api/v1/factor-research/strategies")
    async def list_strategies():
        return await work(lambda: {"strategies": catalog.list()})

    @app.get("/api/v1/factor-research/strategies/{version}")
    async def get_strategy(version: str):
        return await work(lambda: catalog.get(version))

    @app.post("/api/v1/factor-research/strategies")
    async def save_strategy(body: SaveStrategy):
        return await work(lambda: catalog.save(body.declaration, body.expected_version))
