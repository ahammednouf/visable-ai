"""
visable.ai — Dubai Visit Visa Backend
FastAPI + Mindee OCR + Razorpay-ready + improved admin
"""

import os
import json
import uuid
import random
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ===== Config =====
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "rzp_test_XXXXXXXX")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
MINDEE_API_KEY = os.getenv("MINDEE_API_KEY", "")

BASE = Path(__file__).parent
UPLOAD_DIR = BASE / "uploads"
DATA_DIR = BASE / "data"
PUBLIC_DIR = BASE / "public"
DB_FILE = DATA_DIR / "applications.json"

UPLOAD_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)
PUBLIC_DIR.mkdir(exist_ok=True)

app = FastAPI(title="visable.ai", version="1.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def read_db():
    if not DB_FILE.exists():
        DB_FILE.write_text(json.dumps({"applications": []}, indent=2))
    return json.loads(DB_FILE.read_text())

def write_db(data):
    DB_FILE.write_text(json.dumps(data, indent=2))

def now():
    return datetime.utcnow().isoformat() + "Z"

def simulate_ocr():
    samples = [
        {"fullName": "RAHUL SHARMA", "passportNumber": f"Z{random.randint(1000000,9999999)}", "nationality": "INDIA", "dateOfBirth": "1992-08-14", "expiryDate": "2031-05-22", "gender": "Male", "placeOfBirth": "MUMBAI"},
        {"fullName": "PRIYA PATEL", "passportNumber": f"S{random.randint(1000000,9999999)}", "nationality": "INDIA", "dateOfBirth": "1988-03-21", "expiryDate": "2029-11-10", "gender": "Female", "placeOfBirth": "AHMEDABAD"},
        {"fullName": "ARJUN KUMAR", "passportNumber": f"M{random.randint(1000000,9999999)}", "nationality": "INDIA", "dateOfBirth": "1995-12-05", "expiryDate": "2032-07-18", "gender": "Male", "placeOfBirth": "CHENNAI"},
    ]
    return random.choice(samples)

async def run_mindee_ocr(file_path: Path):
    if not MINDEE_API_KEY:
        return None
    try:
        import httpx
        # Try international passport first, then India-specific
        urls = [
            "https://api.mindee.net/v1/products/mindee/passport/v1/predict",
            "https://api.mindee.net/v1/products/mindee/passport_india/v1/predict",
        ]
        headers = {"Authorization": f"Token {MINDEE_API_KEY}"}
        data = None
        async with httpx.AsyncClient(timeout=45.0) as client:
            for url in urls:
                with open(file_path, "rb") as f:
                    files = {"document": (file_path.name, f, "application/octet-stream")}
                    resp = await client.post(url, headers=headers, files=files)
                print("Mindee status:", resp.status_code, url.split("/")[-3])
                if resp.status_code == 200:
                    data = resp.json()
                    break
                else:
                    print("Mindee body:", resp.text[:400])
        if not data:
            return None

        doc = data.get("document", {}).get("inference", {}).get("prediction", {})

        def val(field):
            item = doc.get(field)
            if item is None:
                return ""
            # Single field object
            if isinstance(item, dict):
                return str(item.get("value") or "")
            # List of fields (e.g. given_names)
            if isinstance(item, list):
                parts = []
                for x in item:
                    if isinstance(x, dict) and x.get("value"):
                        parts.append(str(x["value"]))
                    elif isinstance(x, str):
                        parts.append(x)
                return " ".join(parts)
            return str(item)

        given = val("given_names") or val("given_name") or ""
        surname = val("surname") or ""
        full_name = f"{given} {surname}".strip()
        passport_no = val("id_number") or val("passport_number") or ""
        if not passport_no and not full_name:
            print("Mindee returned empty fields:", list(doc.keys()))
            return None

        return {
            "fullName": full_name.upper(),
            "passportNumber": passport_no.upper(),
            "nationality": (val("country") or val("nationality") or val("country_code") or "").upper(),
            "dateOfBirth": val("birth_date") or val("date_of_birth") or "",
            "expiryDate": val("expiry_date") or val("date_of_expiry") or "",
            "gender": val("gender") or "",
            "placeOfBirth": (val("birth_place") or val("place_of_birth") or "").upper(),
            "_source": "mindee",
        }
    except Exception as e:
        print("Mindee exception:", type(e).__name__, str(e))
        return None

async def extract_ocr(front_path: Path):
    if MINDEE_API_KEY:
        result = await run_mindee_ocr(front_path)
        if result and (result.get("passportNumber") or result.get("fullName")):
            return result
        print("Mindee failed or empty, using simulation")
    data = simulate_ocr()
    data["_source"] = "simulated"
    return data

class UpdateApplication(BaseModel):
    personal: Optional[dict] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    visaType: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None

class CreateOrder(BaseModel):
    applicationId: str

class ConfirmPayment(BaseModel):
    applicationId: str
    paymentId: Optional[str] = None
    orderId: Optional[str] = None

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "visable.ai", "ocr": "mindee" if MINDEE_API_KEY else "simulated", "time": now()}

@app.post("/api/upload")
async def upload_documents(passportFront: UploadFile = File(...), passportBack: UploadFile = File(...), photograph: UploadFile = File(...)):
    async def save_file(upload: UploadFile, prefix: str) -> str:
        ext = Path(upload.filename or "file.jpg").suffix or ".jpg"
        filename = f"{prefix}-{uuid.uuid4().hex[:10]}{ext}"
        path = UPLOAD_DIR / filename
        content = await upload.read()
        path.write_bytes(content)
        return filename

    front_name = await save_file(passportFront, "front")
    back_name = await save_file(passportBack, "back")
    photo_name = await save_file(photograph, "photo")

    ocr = await extract_ocr(UPLOAD_DIR / front_name)
    app_id = f"VA-{datetime.utcnow().year}-{uuid.uuid4().hex[:6].upper()}"

    personal = {k: v for k, v in ocr.items() if not k.startswith("_")}
    application = {
        "id": app_id,
        "status": "ocr_done",
        "createdAt": now(),
        "updatedAt": now(),
        "notes": "",
        "files": {"passportFront": front_name, "passportBack": back_name, "photograph": photo_name},
        "ocr": ocr,
        "personal": personal,
        "contact": {"email": None, "phone": None},
        "visa": {"type": None, "amount": None},
        "payment": {"status": "pending", "orderId": None, "paymentId": None, "paidAt": None},
    }

    db = read_db()
    db["applications"].insert(0, application)
    write_db(db)

    return {"success": True, "applicationId": app_id, "ocr": personal, "ocrSource": ocr.get("_source", "simulated"), "message": "OCR completed", "debug": {"source": ocr.get("_source"), "hasMindeeKey": bool(MINDEE_API_KEY)}}

@app.patch("/api/application/{app_id}")
def update_application(app_id: str, body: UpdateApplication):
    db = read_db()
    idx = next((i for i, a in enumerate(db["applications"]) if a["id"] == app_id), None)
    if idx is None:
        raise HTTPException(404, "Application not found")
    app = db["applications"][idx]
    if body.personal:
        app["personal"].update(body.personal)
    if body.email:
        app["contact"]["email"] = body.email
    if body.phone:
        app["contact"]["phone"] = body.phone
    if body.visaType:
        app["visa"]["type"] = body.visaType
        app["visa"]["amount"] = 14900 if body.visaType == "60" else 8900
    if body.status:
        app["status"] = body.status
    if body.notes is not None:
        app["notes"] = body.notes
    if body.email or body.visaType:
        app["status"] = app.get("status") if app.get("status") in ("paid", "approved") else "ready_for_payment"
    app["updatedAt"] = now()
    db["applications"][idx] = app
    write_db(db)
    return {"success": True, "application": app}

@app.post("/api/create-order")
def create_order(body: CreateOrder):
    db = read_db()
    app = next((a for a in db["applications"] if a["id"] == body.applicationId), None)
    if not app:
        raise HTTPException(404, "Application not found")
    if not app["visa"]["type"] or not app["contact"]["email"]:
        raise HTTPException(400, "Complete details first")
    order_id = f"order_{uuid.uuid4().hex[:14]}"
    app["payment"]["orderId"] = order_id
    app["updatedAt"] = now()
    for i, a in enumerate(db["applications"]):
        if a["id"] == body.applicationId:
            db["applications"][i] = app
            break
    write_db(db)
    return {"success": True, "orderId": order_id, "amount": app["visa"]["amount"], "currency": "INR", "key": RAZORPAY_KEY_ID, "name": "visable.ai", "description": f"Dubai {app['visa']['type']}-Day Visit Visa", "prefill": {"email": app["contact"]["email"], "contact": app["contact"]["phone"]}, "applicationId": body.applicationId}

@app.post("/api/confirm-payment")
def confirm_payment(body: ConfirmPayment):
    db = read_db()
    idx = next((i for i, a in enumerate(db["applications"]) if a["id"] == body.applicationId), None)
    if idx is None:
        raise HTTPException(404, "Application not found")
    app = db["applications"][idx]
    app["payment"]["status"] = "paid"
    app["payment"]["paymentId"] = body.paymentId or f"pay_{uuid.uuid4().hex[:12]}"
    app["payment"]["orderId"] = body.orderId or app["payment"]["orderId"]
    app["payment"]["paidAt"] = now()
    app["status"] = "paid"
    app["updatedAt"] = now()
    db["applications"][idx] = app
    write_db(db)
    return {"success": True, "message": "Payment confirmed", "applicationId": body.applicationId, "status": "paid"}

@app.get("/api/application/{app_id}")
def get_application(app_id: str):
    db = read_db()
    app = next((a for a in db["applications"] if a["id"] == app_id), None)
    if not app:
        raise HTTPException(404, "Application not found")
    return {"success": True, "application": app}

@app.get("/api/admin/applications")
def list_applications():
    db = read_db()
    return {"success": True, "total": len(db["applications"]), "applications": db["applications"]}

@app.post("/api/admin/approve/{app_id}")
def approve_application(app_id: str):
    db = read_db()
    idx = next((i for i, a in enumerate(db["applications"]) if a["id"] == app_id), None)
    if idx is None:
        raise HTTPException(404, "Not found")
    db["applications"][idx]["status"] = "approved"
    db["applications"][idx]["updatedAt"] = now()
    db["applications"][idx]["visaNumber"] = f"UAE{str(int(datetime.utcnow().timestamp()))[-8:]}"
    write_db(db)
    return {"success": True, "application": db["applications"][idx]}

@app.delete("/api/admin/application/{app_id}")
def delete_application(app_id: str):
    db = read_db()
    before = len(db["applications"])
    db["applications"] = [a for a in db["applications"] if a["id"] != app_id]
    if len(db["applications"]) == before:
        raise HTTPException(404, "Not found")
    write_db(db)
    return {"success": True}


@app.get("/api/ocr-debug")
async def ocr_debug():
    """Check if Mindee key works"""
    info = {
        "has_key": bool(MINDEE_API_KEY),
        "key_prefix": (MINDEE_API_KEY[:8] + "...") if MINDEE_API_KEY else None,
    }
    if not MINDEE_API_KEY:
        info["error"] = "MINDEE_API_KEY not set"
        return info
    try:
        import httpx
        # Minimal test - list or invalid call to see auth
        async with httpx.AsyncClient(timeout=15.0) as client:
            # Use a tiny fake request to test auth
            resp = await client.get(
                "https://api.mindee.net/v1/products/mindee/passport/v1",
                headers={"Authorization": f"Token {MINDEE_API_KEY}"},
            )
            info["auth_status"] = resp.status_code
            info["auth_body"] = resp.text[:300]
    except Exception as e:
        info["exception"] = str(e)
    return info


app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

@app.get("/")
def serve_index():
    return FileResponse(PUBLIC_DIR / "index.html")

@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    file_path = PUBLIC_DIR / full_path
    if file_path.exists() and file_path.is_file():
        return FileResponse(file_path)
    return FileResponse(PUBLIC_DIR / "index.html")
