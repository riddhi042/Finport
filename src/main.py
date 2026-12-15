from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI

from src import assess

load_dotenv()


@asynccontextmanager
async def lifespan(_app):
    assess.init()
    yield


app = FastAPI(title="CrossBorder AI risk scoring", lifespan=lifespan)
app.include_router(assess.router)


@app.get("/health")
def health():
    return {"status": "ok"}
