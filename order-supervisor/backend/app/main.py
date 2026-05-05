from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import supervisors, runs
from app.db.database import engine, Base

app = FastAPI(title="Order Supervisor API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create tables on startup
@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

app.include_router(supervisors.router, prefix="/api/supervisors", tags=["supervisors"])
app.include_router(runs.router, prefix="/api/runs", tags=["runs"])

@app.get("/health")
async def health():
    return {"status": "ok"}
