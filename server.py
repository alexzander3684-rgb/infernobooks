import os
import json
from typing import List, Dict, Any

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import stripe

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
MEDIA_DIR = os.path.join(ROOT, "media")
PRODUCTS_JSON = os.path.join(DATA_DIR, "products.json")

templates = Jinja2Templates(directory=os.path.join(ROOT, "templates"))

app = FastAPI()

# Static files
app.mount("/static", StaticFiles(directory=os.path.join(ROOT, "static")), name="static")
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")

# ENV CONFIG
STRIPE_MODE = os.getenv("STRIPE_MODE", "TEST").upper()   # TEST or LIVE
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")

if STRIPE_MODE == "LIVE":
    stripe.api_key = os.getenv("STRIPE_SECRET_KEY_LIVE", "")
    STRIPE_PUBLISHABLE = os.getenv("STRIPE_PUBLISHABLE_KEY_LIVE", "")
else:
    stripe.api_key = os.getenv("STRIPE_SECRET_KEY_TEST", "")
    STRIPE_PUBLISHABLE = os.getenv("STRIPE_PUBLISHABLE_KEY_TEST", "")

def load_products() -> List[Dict[str, Any]]:
    if not os.path.exists(PRODUCTS_JSON):
        return []
    with open(PRODUCTS_JSON, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return []

def get_product(product_id: str) -> Dict[str, Any]:
    products = load_products()
    for p in products:
        if p["id"] == product_id:
            return p
    raise HTTPException(status_code=404, detail="Product not found")

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    products = load_products()
    products = sorted(products, key=lambda p: p["title"])
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "products": products,
            "store_name": "InfernoBooks",
            "stripe_publishable_key": STRIPE_PUBLISHABLE,
            "mode": STRIPE_MODE,
        }
    )

@app.get("/product/{product_id}", response_class=HTMLResponse)
async def product_page(request: Request, product_id: str):
    product = get_product(product_id)
    return templates.TemplateResponse(
        "product.html",
        {
            "request": request,
            "product": product,
            "store_name": "InfernoBooks",
            "stripe_publishable_key": STRIPE_PUBLISHABLE,
            "mode": STRIPE_MODE,
        }
    )

@app.post("/buy/{product_id}")
async def buy(product_id: str):
    product = get_product(product_id)

    if not stripe.api_key:
        raise HTTPException(status_code=500, detail="Stripe is not configured")

    try:
        session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            mode="payment",
            line_items=[{
                "price_data": {
                    "currency": "usd",
                    "product_data": {"name": product["title"]},
                    "unit_amount": product["price_cents"],
                },
                "quantity": 1,
            }],
            success_url=f"{BASE_URL}/success?pid={product_id}",
            cancel_url=f"{BASE_URL}/cancel?pid={product_id}",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return RedirectResponse(session.url, status_code=303)

@app.get("/success", response_class=HTMLResponse)
async def success(request: Request, pid: str = ""):
    product = get_product(pid) if pid else None
    return templates.TemplateResponse(
        "success.html",
        {
            "request": request,
            "product": product,
            "store_name": "InfernoBooks",
        }
    )

@app.get("/cancel", response_class=HTMLResponse)
async def cancel(request: Request, pid: str = ""):
    product = get_product(pid) if pid else None
    return templates.TemplateResponse(
        "cancel.html",
        {
            "request": request,
            "product": product,
            "store_name": "InfernoBooks",
        }
    )
