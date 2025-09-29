from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse, FileResponse, HTMLResponse
from pydantic import BaseModel, EmailStr
import pymongo
import random
import string
import io
import qrcode
import os

app = FastAPI()

# MongoDB setup
MONGO_URI = "mongodb://localhost:27017/"
client = pymongo.MongoClient(MONGO_URI)
db = client["qrdb"]
collection = db["qrcodes"]

# Directory for storing QR images
QR_IMAGES_DIR = "qr_code_images"
os.makedirs(QR_IMAGES_DIR, exist_ok=True)

# Pydantic model for input
class QRInput(BaseModel):
    name: str
    mobile: str
    mailid: EmailStr
    item: str
    quantity: int

# Generate a random verification code
def generate_verification_code(length=6):
    return ''.join(random.choices(string.digits, k=length))

# Create a QR code image and return as BytesIO
def create_qr_code(data: str):
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color='black', back_color='white')
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return buf

@app.post("/generate_qr/")
async def generate_qr_code(input: QRInput):
    if not all([input.name.strip(), input.mobile.strip(), input.mailid.strip(), input.item.strip()]):
        raise HTTPException(status_code=400, detail="All fields are required.")
    if input.quantity <= 0:
        raise HTTPException(status_code=400, detail="Quantity must be positive.")

    verification_code = generate_verification_code()
    record = {
        "name": input.name,
        "mobile": input.mobile,
        "mailid": input.mailid,
        "item": input.item,
        "quantity": input.quantity,
        "verification_code": verification_code
    }
    collection.insert_one(record)
    qr_data = (
        f"Name: {input.name}\n"
        f"Mail ID: {input.mailid}\n"
        f"Mobile: {input.mobile}\n"
        f"Item: {input.item}\n"
        f"Quantity: {input.quantity}\n"
        f"Verification Code: {verification_code}"
    )
    qr_img_bytes = create_qr_code(qr_data)

    # Save QR image to disk
    qr_img_path = os.path.join(QR_IMAGES_DIR, f"{verification_code}.png")
    with open(qr_img_path, "wb") as f:
        f.write(qr_img_bytes.getbuffer())

    # Return QR image as streaming response
    qr_img_bytes.seek(0)
    return StreamingResponse(qr_img_bytes, media_type="image/png")

@app.get("/verify_qr/")
async def verify_qr(verification_code: str = Query(...)):
    record = collection.find_one({"verification_code": verification_code})
    if not record:
        raise HTTPException(status_code=404, detail="Verification code not found")
    record.pop('_id', None)
    return record

@app.get("/qr_image/{verification_code}")
async def qr_image(verification_code: str):
    img_path = os.path.join(QR_IMAGES_DIR, f"{verification_code}.png")
    if os.path.exists(img_path):
        return FileResponse(img_path, media_type="image/png")
    else:
        raise HTTPException(status_code=404, detail="QR image not found")

@app.get("/verify_qr_web/{verification_code}", response_class=HTMLResponse)
async def verify_qr_web(verification_code: str):
    record = collection.find_one({"verification_code": verification_code})
    if not record:
        return HTMLResponse("<h2 style='color:red;'>Not Verified!</h2>")
    details = "<br>".join([f"<b>{k}:</b> {v}" for k, v in record.items() if k != '_id'])
    return HTMLResponse(f"<h2 style='color:green;'>Verified!</h2><p>{details}</p>")

@app.get("/view_qrs/", response_class=HTMLResponse)
async def view_qrs():
    records = list(collection.find())
    html = "<h1>QR Code Records</h1><ul>"
    for rec in records:
        vcode = rec["verification_code"]
        img_url = f"/qr_image/{vcode}"
        verify_url = f"/verify_qr_web/{vcode}"
        html += (
            f"<li>{rec['name']} - "
            f"<a href='{img_url}' target='_blank'>QR Image</a> - "
            f"<a href='{verify_url}' target='_blank'>Verify</a></li>"
        )
    html += "</ul>"
    return HTMLResponse(html)