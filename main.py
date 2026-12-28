"""
visable.ai — Dubai Visit Visa Backend
FastAPI + local storage + OCR simulation + payment flow
"""

import os
import json
import uuid
import random
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ===== Paths =====
BASE = Path(__file__).parent
UPLOAD_DIR = BASE / "uploads"
DATA_DIR = BASE / "data"
PUBLIC_DIR = BASE / "public"
DB_FILE = DATA_DIR / "applications.json"

UPLOAD_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)
PUBLIC_DIR.mkdir(exist_ok=True)

# ===== App =====
app = FastAPI(title="visable.ai", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===== DB helpers =====
def read_db():
    if not DB_FILE.exists():
        DB_FILE.write_text(json.dumps({"applications": []}, indent=2))
    return json.loads(DB_FILE.read_text())

def write_db(data):
    DB_FILE.write_text(json.dumps(data, indent=2))

def now():
    return datetime.utcnow().isoformat() + "Z"

# ===== OCR Simulation =====
def simulate_ocr():
    samples = [
        {
            "fullName": "RAHUL SHARMA",
            "passportNumber": f"Z{random.randint(1000000, 9999999)}",
            "nationality": "INDIA",
            "dateOfBirth": "1992-08-14",
            "expiryDate": "2031-05-22",
            "gender": "Male",
            "placeOfBirth": "MUMBAI",
        },
        {
            "fullName": "PRIYA PATEL",
            "passportNumber": f"S{random.randint(1000000, 9999999)}",
            "nationality": "INDIA",
            "dateOfBirth": "1988-03-21",
            "expiryDate": "2029-11-10",
            "gender": "Female",
            "placeOfBirth": "AHMEDABAD",
        },
        {
            "fullName": "ARJUN KUMAR",
            "passportNumber": f"M{random.randint(1000000, 9999999)}",
            "nationality": "INDIA",
            "dateOfBirth": "1995-12-05",
            "expiryDate": "2032-07-18",
            "gender": "Male",
            "placeOfBirth": "CHENNAI",
        },
        {
            "fullName": "SNEHA REDDY",
            "passportNumber": f"T{random.randint(1000000, 9999999)}",
            "nationality": "INDIA",
            "dateOfBirth": "1990-06-30",
            "expiryDate": "2030-01-15",
            "gender": "Female",
            "placeOfBirth": "HYDERABAD",
        },
    ]
    return random.choice(samples)

# ===== Models =====
class UpdateApplication(BaseModel):
    personal: Optional[dict] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    visaType: Optional[str] = None

class CreateOrder(BaseModel):
    applicationId: str

class ConfirmPayment(BaseModel):
    applicationId: str
    paymentId: Optional[str] = None
    orderId: Optional[str] = None

# ===== Routes =====

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "visable.ai", "time": now()}

@app.post("/api/upload")
async def upload_documents(
    passportFront: UploadFile = File(...),
    passportBack: UploadFile = File(...),
    photograph: UploadFile = File(...),
):
    """Upload 3 files → save → run OCR → create application"""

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

    ocr = simulate_ocr()
    app_id = f"VA-{datetime.utcnow().year}-{uuid.uuid4().hex[:6].upper()}"

    application = {
        "id": app_id,
        "status": "ocr_done",
        "createdAt": now(),
        "updatedAt": now(),
        "files": {
            "passportFront": front_name,
            "passportBack": back_name,
            "photograph": photo_name,
        },
        "ocr": ocr,
        "personal": dict(ocr),
        "contact": {"email": None, "phone": None},
        "visa": {"type": None, "amount": None},
        "payment": {
            "status": "pending",
            "orderId": None,
            "paymentId": None,
            "paidAt": None,
        },
    }

    db = read_db()
    db["applications"].insert(0, application)
    write_db(db)

    return {
        "success": True,
        "applicationId": app_id,
        "ocr": ocr,
        "message": "Documents uploaded and OCR completed",
    }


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
        # Amount in paise (for Razorpay)
        app["visa"]["amount"] = 14900 if body.visaType == "60" else 8900

    app["status"] = "ready_for_payment"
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
        raise HTTPException(400, "Complete details and visa type first")

    order_id = f"order_{uuid.uuid4().hex[:14]}"
    amount = app["visa"]["amount"]

    app["payment"]["orderId"] = order_id
    app["updatedAt"] = now()

    # save
    for i, a in enumerate(db["applications"]):
        if a["id"] == body.applicationId:
            db["applications"][i] = app
            break
    write_db(db)

    return {
        "success": True,
        "orderId": order_id,
        "amount": amount,
        "currency": "INR",
        "key": "rzp_test_XXXXXXXX",  # Replace with real Razorpay test key
        "name": "visable.ai",
        "description": f"Dubai {app['visa']['type']}-Day Visit Visa",
        "prefill": {
            "email": app["contact"]["email"],
            "contact": app["contact"]["phone"],
        },
        "applicationId": body.applicationId,
    }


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

    return {
        "success": True,
        "message": "Payment confirmed. Application is now being processed.",
        "applicationId": body.applicationId,
        "status": "paid",
    }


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
    return {
        "success": True,
        "total": len(db["applications"]),
        "applications": db["applications"],
    }


@app.post("/api/admin/approve/{app_id}")
def approve_application(app_id: str):
    db = read_db()
    idx = next((i for a, i in enumerate(db["applications"]) if a["id"] == app_id), None)
    # fix
    idx = next((i for i, a in enumerate(db["applications"]) if a["id"] == app_id), None)
    if idx is None:
        raise HTTPException(404, "Not found")

    db["applications"][idx]["status"] = "approved"
    db["applications"][idx]["updatedAt"] = now()
    db["applications"][idx]["visaNumber"] = f"UAE{str(int(datetime.utcnow().timestamp()))[-8:]}"
    write_db(db)
    return {"success": True, "application": db["applications"][idx]}


# ===== Serve frontend =====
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


if __name__ == "__main__":
    import uvicorn
    print("\n" + "=" * 45)
    print("  visable.ai backend is LIVE")
    print("  → http://localhost:3000")
    print("=" * 45 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=3000)
