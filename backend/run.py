import uvicorn


if __name__ == "__main__":
    # Local development entrypoint: `python run.py`.
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000)
