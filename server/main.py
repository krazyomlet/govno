import base64
import json
import os
import re
import urllib.error
import urllib.request
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Vrode API")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
PROMPT = "Ты решаешь тестовые задания по скриншоту. Верни только JSON вида {\"mode\":\"btn|val|unknown\",\"ans\":\"...\"}. Для выбора 1..4 верни btn и одну цифру; для короткого ответа val; если нечитаемо unknown и ?. Без пояснений."
QWEN_MODELS = ["qwen/qwen4-max", "qwen/qwen4-35b-a3b"]
GEMINI_MODELS = ["gemini-2.5-flash-lite"]
APP_TOKEN = os.environ.get("APP_TOKEN", "").strip()
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

class SolveRequest(BaseModel):
    mime: str = "image/jpeg"
    image_b64: str

def parse_answer(raw):
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip(), flags=re.I|re.S)
    try:
        obj=json.loads(s)
        ans=str(obj.get("ans") or obj.get("answer") or "?").strip().rstrip(".")
        mode=str(obj.get("mode") or ("btn" if ans in {"1","2","3","4"} else "val"))
        if ans and ans != "?": return mode, ans
    except Exception: pass
    m=re.search(r"\b([1-4])\b", s)
    if m: return "btn",m.group(1)
    line=s.splitlines()[0].strip().rstrip(".") if s else ""
    return ("val",line[:64]) if line and line != "?" else ("unknown","?")

def post_json(url, body, headers=None):
    req=urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type":"application/json", **(headers or {})}, method="POST")
    with urllib.request.urlopen(req, timeout=70) as r: return json.loads(r.read().decode("utf-8", "replace"))

def call_qwen(model, mime, img):
    data=post_json(OPENROUTER_URL, {"model":model,"temperature":0,"max_tokens":80,"messages":[{"role":"system","content":PROMPT},{"role":"user","content":[{"type":"text","text":"Ответь строго в заданном JSON."},{"type":"image_url","image_url":{"url":f"data:{mime};base64,{img}"}}]}]}, {"Authorization":"Bearer "+OPENROUTER_API_KEY})
    choices=data.get("choices") or []
    if not choices: raise RuntimeError("NO_CHOICES")
    msg=(choices[0] or {}).get("message") or {}
    content=msg.get("content") or ""
    if isinstance(content,list): content="\n".join(str(x.get("text") or "") for x in content if isinstance(x,dict))
    mode,ans=parse_answer(content)
    if ans=="?": raise RuntimeError("UNPARSEABLE")
    return mode,ans

def call_gemini(model,mime,img):
    url=GEMINI_URL.format(model=model,key=GEMINI_API_KEY)
    data=post_json(url,{"contents":[{"parts":[{"text":PROMPT},{"inline_data":{"mime_type":mime,"data":img}}]}],"generationConfig":{"temperature":0,"maxOutputTokens":80}})
    candidates=data.get("candidates") or []
    if not candidates: raise RuntimeError("NO_CANDIDATES")
    parts=((candidates[0] or {}).get("content") or {}).get("parts") or []
    content="\n".join(str(p.get("text") or "") for p in parts if isinstance(p,dict))
    mode,ans=parse_answer(content)
    if ans=="?": raise RuntimeError("UNPARSEABLE")
    return mode,ans

@app.get("/")
def health(): return {"status":"ok","service":"vrode-api"}

@app.post("/solve")
def solve(payload: SolveRequest, authorization: str = Header(default="")):
    if not APP_TOKEN or authorization != "Bearer " + APP_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")
    if not OPENROUTER_API_KEY and not GEMINI_API_KEY:
        raise HTTPException(status_code=503, detail="No provider API keys configured")
    try:
        raw=base64.b64decode(payload.image_b64, validate=True)
        if len(raw)>8*1024*1024: raise HTTPException(status_code=413, detail="Image too large")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid image data")
    errors=[]
    if OPENROUTER_API_KEY:
        for model in QWEN_MODELS:
            try:
                mode,ans=call_qwen(model,payload.mime,payload.image_b64)
                return {"mode":mode,"ans":ans,"model":model}
            except Exception as e: errors.append(model+":"+str(e)[:120])
    if GEMINI_API_KEY:
        for model in GEMINI_MODELS:
            try:
                mode,ans=call_gemini(model,payload.mime,payload.image_b64)
                return {"mode":mode,"ans":ans,"model":model}
            except Exception as e: errors.append(model+":"+str(e)[:120])
    raise HTTPException(status_code=502, detail="; ".join(errors)[-700:] or "All providers failed")
