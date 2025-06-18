from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import asyncio
import scorm_chat.scorm_search_agent as scorm_search_agent

app = FastAPI()

@app.post("/scorm")
async def get_scorm_info(request: Request):
    data = await request.json()
    prompt = data.get("prompt") or HTTPException(400, "Missing prompt")

    answer = await scorm_search_agent.run_chat(prompt)
    return {"response": answer}

# To run: uvicorn app:app --host 0.0.0.0 --port 8000