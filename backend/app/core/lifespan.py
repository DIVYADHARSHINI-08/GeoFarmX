"""
Application lifecycle management for GeoFarmX.

Manages startup and shutdown resources associated
with the FastAPI application.
"""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.db.session import dispose_database


@asynccontextmanager
async def lifespan(
    app: FastAPI,
) -> AsyncIterator[None]:
    """
    Manage resources for the FastAPI application.

    Database connections are created lazily when
    required by the application.

    Cached database resources are released during
    application shutdown.
    """

    try:

        # Application startup.
        yield

    finally:

        # Application shutdown.
        await run_in_threadpool(dispose_database)