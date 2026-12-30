from fastapi import FastAPI

from app.api.routes import diagnosis, medication, surgery

app = FastAPI(title="MedicalQualityV2")

for module in (diagnosis, surgery, medication):
    app.include_router(module.router)


@app.get("/health")
def health():
    return {"status": "ok"}
