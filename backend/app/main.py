from fastapi import FastAPI

app = FastAPI(title="DateBites API")


@app.get("/health")
def health():
    return {"status": "ok"}
