import sys
import os
sys.path.append(os.getcwd())

from fastapi import FastAPI, UploadFile, File,HTTPException
from app.main import app

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    import uvicorn
    port = int(os.getenv("PORT", 8001))
    uvicorn.run(app, host="0.0.0.0", port=port)
