# visable.ai — Production Ready

## Local run
```bash
pip install -r requirements.txt
py -m uvicorn main:app --host 0.0.0.0 --port 3000
```

## Deploy on Railway (Best & Easiest)

1. Go to https://railway.app and login with GitHub
2. New Project → Deploy from GitHub (or Empty Project)
3. Upload / connect this code
4. In Variables add:
   RAZORPAY_KEY_ID = your key
   RAZORPAY_KEY_SECRET = your secret
5. Start command:
   uvicorn main:app --host 0.0.0.0 --port $PORT

## Get Razorpay keys
https://dashboard.razorpay.com → Settings → API Keys (Test mode first)

## Admin panel
/admin.html
