# visable.ai — Final Live Product

Dubai Visit Visa platform. Customer only uploads passport front + back + photo. AI does the rest.

---

## Quick Start

```bash
cd visable-ai-backend
pip install fastapi uvicorn python-multipart aiofiles
python3 -m uvicorn main:app --host 0.0.0.0 --port 3000
```

Open:
- **Website** → http://localhost:3000
- **Admin**   → http://localhost:3000/admin.html

---

## What works

| Feature | Status |
|---------|--------|
| Clean modern website | Yes |
| Upload Passport Front + Back + Photo | Yes |
| Files saved on server | Yes |
| OCR auto-extracts data | Yes (simulated – ready for real OCR) |
| Customer reviews & edits data | Yes |
| Email + Phone + Visa type | Yes |
| Razorpay payment flow | Yes (demo mode + real ready) |
| Application stored in DB | Yes |
| Admin dashboard | Yes |
| Approve applications | Yes |

---

## Customer Flow

1. Open site → Upload 3 files
2. OCR reads passport → shows extracted data
3. Customer reviews / edits
4. Adds email + phone + chooses 30/60 day visa
5. Clicks Submit & Pay
6. Razorpay opens (or demo auto-confirm)
7. Payment success → Application status = paid
8. You see it in Admin and can mark as Approved

---

## Connect Real Razorpay (India)

1. Go to https://dashboard.razorpay.com → Settings → API Keys
2. Create Test keys first
3. Open main.py
4. Find the line with: "key": "rzp_test_XXXXXXXX"
5. Replace with your real Key ID
6. Restart the server

For live payments later, switch to Live keys.

---

## Folder Structure

```
visable-ai-backend/
├── main.py                 ← Backend (FastAPI)
├── public/
│   ├── index.html          ← Customer website
│   └── admin.html          ← Admin dashboard
├── uploads/                ← Passport & photo files
├── data/
│   └── applications.json   ← All applications
└── README.md
```

---

## API

- GET  /api/health
- POST /api/upload
- PATCH /api/application/:id
- POST /api/create-order
- POST /api/confirm-payment
- GET  /api/application/:id
- GET  /api/admin/applications
- POST /api/admin/approve/:id

---

## Deploy

Recommended: Railway.app / Render.com / any VPS

Start command:
```
uvicorn main:app --host 0.0.0.0 --port $PORT
```
