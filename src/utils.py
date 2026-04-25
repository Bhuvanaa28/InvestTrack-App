import os
import json
import uuid
import threading

# Path to the shared storage file - handles src/ folder structure
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORAGE_PATH = os.path.join(BASE_DIR, 'data', 'storage.json')
_file_lock = threading.Lock()

def load_storage():
    """Helper to read storage.json with schema migration"""
    with _file_lock:
        if not os.path.exists(STORAGE_PATH):
            return {
                "apiKey": "",
                "watchlist": [],
                "historicalCache": {},
                "pendingAlerts": [],
                "alertHistory": []
            }
        try:
            with open(STORAGE_PATH, 'r') as f:
                data = json.load(f)
                # Migration: Ensure each watchlist item has an 'alerts' list
                watchlist = data.get("watchlist", [])
                for item in watchlist:
                    if "alerts" not in item:
                        item["alerts"] = []
                        # Logic to preserve old singular alert if present
                        if item.get("alertEnabled") and item.get("alertPrice"):
                            item["alerts"].append({
                                "id": str(uuid.uuid4()),
                                "type": "price_level",
                                "direction": "down" if item["alertPrice"] < item.get("price", 0) else "up",
                                "threshold_value": item["alertPrice"],
                                "threshold_unit": "price",
                                "time_window": "active",
                                "confidence": "high",
                                "source": "user_defined"
                            })
                # Migration: Handle triggeredAlerts rename
                if "triggeredAlerts" in data:
                    data["pendingAlerts"] = data.pop("triggeredAlerts")
                    data["alertHistory"] = data.get("alertHistory", [])
                return data
        except Exception as e:
            print(f"Error loading storage: {e}")
            return {"watchlist": [], "pendingAlerts": [], "alertHistory": [], "historicalCache": {}}

def save_storage(data):
    """Helper to write to storage.json"""
    with _file_lock:
        os.makedirs(os.path.dirname(STORAGE_PATH), exist_ok=True)
        try:
            with open(STORAGE_PATH, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"Error saving storage: {e}")

def get_prices_from_storage(symbol):
    """Helper to read historical closes for a symbol from storage.json"""
    data = load_storage()
    historical = data.get('historicalCache', {})
    stock_data = historical.get(symbol, {})
    return stock_data.get('closes', [])