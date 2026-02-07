from flask import Flask, jsonify, request, session, send_file
from flask_cors import CORS
import os, json, uuid, time
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "data.json")
ONLINE_FILE = os.path.join(BASE_DIR, "online_users.json")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "skillswap-secret-key-" + str(time.time()))
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = False  # Railway will handle SSL
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = 86400  # 24 hours

CORS(app, supports_credentials=True, origins=["*"])

# Available skills for selection
AVAILABLE_SKILLS = [
    "Cooking", "Plumbing", "Electrical Work", "Gardening", "Tutoring",
    "Programming", "Graphic Design", "Car Repair", "Home Cleaning", 
    "Baby Sitting", "Yoga/Fitness", "Music Lessons", "Language Teaching",
    "Photography", "Writing/Editing", "Marketing", "Accounting", "Legal Advice"
]

def init_db():
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w") as f:
            json.dump({"users": [], "requests": []}, f, indent=2)
    
    if not os.path.exists(ONLINE_FILE):
        with open(ONLINE_FILE, "w") as f:
            json.dump({}, f, indent=2)

def load_db():
    try:
        with open(DB_FILE, "r") as f:
            return json.load(f)
    except:
        return {"users": [], "requests": []}

def save_db(db):
    with open(DB_FILE, "w") as f:
        json.dump(db, f, indent=2)

def update_online_status(user_id, status=True):
    try:
        with open(ONLINE_FILE, "r") as f:
            online_data = json.load(f)
    except:
        online_data = {}
    
    if status:
        online_data[user_id] = time.time()
    elif user_id in online_data:
        del online_data[user_id]
    
    current_time = time.time()
    online_data = {uid: t for uid, t in online_data.items() if current_time - t < 300}
    
    with open(ONLINE_FILE, "w") as f:
        json.dump(online_data, f, indent=2)
    
    return list(online_data.keys())

def get_online_users():
    try:
        with open(ONLINE_FILE, "r") as f:
            online_data = json.load(f)
        current_time = time.time()
        return [uid for uid, t in online_data.items() if current_time - t < 300]
    except:
        return []

init_db()

# ---------- CONNECTION CHECK ----------
@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({
        "status": "healthy",
        "timestamp": time.time(),
        "session_active": "user_id" in session,
        "environment": "production"
    })

# ---------- PAGES ----------
@app.route("/")
def home():
    return send_file(os.path.join(BASE_DIR, "index.html"))

@app.route("/dashboard")
def dashboard():
    return send_file(os.path.join(BASE_DIR, "dashboard.html"))

# ---------- AUTH ----------
@app.route("/api/register", methods=["POST"])
def register():
    data = request.json
    
    if not data:
        return jsonify({"error": "No data"}), 400
    
    required = ["username", "email", "password", "address", "skills"]
    for field in required:
        if not data.get(field):
            return jsonify({"error": f"Missing {field}"}), 400
    
    skills = data.get("skills", [])
    if not isinstance(skills, list) or len(skills) != 5:
        return jsonify({"error": "Please select exactly 5 skills"}), 400
    
    for skill in skills:
        if skill not in AVAILABLE_SKILLS:
            return jsonify({"error": f"Invalid skill: {skill}"}), 400

    db = load_db()
    
    if any(u["email"] == data["email"] for u in db["users"]):
        return jsonify({"error": "Email already exists"}), 400

    new_user = {
        "id": str(uuid.uuid4()),
        "username": data["username"],
        "email": data["email"],
        "password": data["password"],  # In production, consider hashing passwords
        "address": data["address"],
        "skills": skills,
        "credits": 3,
        "helps_given": 0,
        "helps_received": 0,
        "rating": 5.0,
        "total_transactions": 0,
        "created_at": datetime.now().isoformat(),
        "last_seen": time.time()
    }
    
    db["users"].append(new_user)
    save_db(db)
    
    session["user_id"] = new_user["id"]
    session["username"] = new_user["username"]
    
    update_online_status(new_user["id"], True)
    
    return jsonify({
        "success": True, 
        "user": {
            "id": new_user["id"],
            "username": new_user["username"],
            "email": new_user["email"],
            "address": new_user["address"],
            "skills": new_user["skills"],
            "credits": new_user["credits"],
            "rating": new_user["rating"]
        }
    })

@app.route("/api/login", methods=["POST"])
def login():
    data = request.json
    
    if not data or "email" not in data or "password" not in data:
        return jsonify({"error": "Need email and password"}), 400
    
    db = load_db()
    
    for user in db["users"]:
        if user["email"] == data["email"] and user["password"] == data["password"]:
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            
            user["last_seen"] = time.time()
            save_db(db)
            update_online_status(user["id"], True)
            
            return jsonify({
                "success": True,
                "user": {
                    "id": user["id"],
                    "username": user["username"],
                    "email": user["email"],
                    "address": user["address"],
                    "skills": user["skills"],
                    "credits": user["credits"],
                    "rating": user["rating"]
                }
            })
    
    return jsonify({"error": "Wrong email or password"}), 401

@app.route("/api/logout", methods=["POST"])
def logout():
    if "user_id" in session:
        update_online_status(session["user_id"], False)
    session.clear()
    return jsonify({"success": True})

@app.route("/api/current_user", methods=["GET"])
def current_user():
    if "user_id" not in session:
        return jsonify({"user": None})
    
    update_online_status(session["user_id"], True)
    
    db = load_db()
    for user in db["users"]:
        if user["id"] == session["user_id"]:
            user["last_seen"] = time.time()
            save_db(db)
            
            return jsonify({
                "user": {
                    "id": user["id"],
                    "username": user["username"],
                    "email": user["email"],
                    "address": user["address"],
                    "skills": user["skills"],
                    "credits": user["credits"],
                    "rating": user["rating"],
                    "helps_given": user.get("helps_given", 0),
                    "helps_received": user.get("helps_received", 0),
                    "total_transactions": user.get("total_transactions", 0)
                }
            })
    
    return jsonify({"user": None})

# ---------- USERS & PROFILES ----------
@app.route("/api/users", methods=["GET"])
def list_users():
    if "user_id" not in session:
        return jsonify({"error": "Login required"}), 401
    
    db = load_db()
    online_users = get_online_users()
    
    users_list = []
    for user in db["users"]:
        if user["id"] == session["user_id"]:
            continue
        
        users_list.append({
            "id": user["id"],
            "username": user["username"],
            "address": user["address"],
            "skills": user["skills"],
            "rating": user["rating"],
            "helps_given": user.get("helps_given", 0),
            "helps_received": user.get("helps_received", 0),
            "total_transactions": user.get("total_transactions", 0),
            "is_online": user["id"] in online_users
        })
    
    return jsonify({"users": users_list})

@app.route("/api/users/<user_id>", methods=["GET"])
def get_user_profile(user_id):
    if "user_id" not in session:
        return jsonify({"error": "Login required"}), 401
    
    db = load_db()
    online_users = get_online_users()
    
    for user in db["users"]:
        if user["id"] == user_id:
            return jsonify({
                "user": {
                    "id": user["id"],
                    "username": user["username"],
                    "address": user["address"],
                    "skills": user["skills"],
                    "rating": user["rating"],
                    "credits": user["credits"],
                    "helps_given": user.get("helps_given", 0),
                    "helps_received": user.get("helps_received", 0),
                    "total_transactions": user.get("total_transactions", 0),
                    "created_at": user.get("created_at", ""),
                    "is_online": user["id"] in online_users
                }
            })
    
    return jsonify({"error": "User not found"}), 404

@app.route("/api/online_users", methods=["GET"])
def online_users():
    if "user_id" not in session:
        return jsonify({"online_count": 0, "users": []})
    
    online_user_ids = get_online_users()
    db = load_db()
    
    online_list = []
    for user in db["users"]:
        if user["id"] in online_user_ids and user["id"] != session["user_id"]:
            online_list.append({
                "id": user["id"],
                "username": user["username"],
                "skills": user["skills"][:3]
            })
    
    return jsonify({
        "online_count": len(online_list),
        "users": online_list
    })

# ---------- SKILLS ----------
@app.route("/api/skills", methods=["GET"])
def get_skills():
    return jsonify({"skills": AVAILABLE_SKILLS})

# ---------- REQUESTS ----------
@app.route("/api/requests", methods=["GET"])
def list_requests():
    db = load_db()
    
    user_credits = None
    user_skills = []
    if "user_id" in session:
        for user in db["users"]:
            if user["id"] == session["user_id"]:
                user_credits = user["credits"]
                user_skills = user.get("skills", [])
                break
    
    categorized_requests = {}
    all_requests = db["requests"][::-1]
    
    for req in all_requests:
        category = req.get("category", "General")
        if category not in categorized_requests:
            categorized_requests[category] = []
        categorized_requests[category].append(req)
    
    return jsonify({
        "categorized_requests": categorized_requests,
        "all_requests": all_requests,
        "user_credits": user_credits,
        "user_skills": user_skills
    })

@app.route("/api/requests/filter/<skill>", methods=["GET"])
def filter_requests_by_skill(skill):
    if "user_id" not in session:
        return jsonify({"error": "Login required"}), 401
    
    db = load_db()
    filtered = [req for req in db["requests"] if req.get("category") == skill]
    
    return jsonify({
        "requests": filtered[::-1],
        "skill": skill
    })

@app.route("/api/requests", methods=["POST"])
def create_request():
    if "user_id" not in session:
        return jsonify({"error": "Please login first"}), 401
    
    data = request.json
    
    if not data or not data.get("title") or not data.get("description"):
        return jsonify({"error": "Need title and description"}), 400
    
    db = load_db()
    
    user = None
    for u in db["users"]:
        if u["id"] == session["user_id"]:
            user = u
            break
    
    if not user:
        return jsonify({"error": "User not found"}), 404
    
    if user["credits"] < 1:
        return jsonify({"error": "You need at least 1 credit to create a request. Help someone first to earn credits!"}), 400
    
    new_request = {
        "id": str(uuid.uuid4()),
        "title": data["title"],
        "description": data["description"],
        "category": data.get("category", "General"),
        "created_by_id": user["id"],
        "created_by": user["username"],
        "address": user["address"],
        "status": "open",
        "offers": [],
        "completion_message": "",
        "created_at": datetime.now().isoformat(),
        "skill_match": []
    }
    
    category = data.get("category", "General")
    for u in db["users"]:
        if u["id"] != user["id"] and category in u.get("skills", []):
            new_request["skill_match"].append(u["id"])
    
    user["credits"] -= 1
    user["helps_received"] = user.get("helps_received", 0) + 1
    
    db["requests"].append(new_request)
    save_db(db)
    
    return jsonify({
        "success": True, 
        "credits_left": user["credits"],
        "request_id": new_request["id"]
    })

# ---------- OFFERS ----------
@app.route("/api/requests/<request_id>/offer", methods=["POST"])
def offer_help(request_id):
    if "user_id" not in session:
        return jsonify({"error": "Please login first"}), 401
    
    db = load_db()
    
    user = None
    for u in db["users"]:
        if u["id"] == session["user_id"]:
            user = u
            break
    
    if not user:
        return jsonify({"error": "User not found"}), 404
    
    request_found = None
    for req in db["requests"]:
        if req["id"] == request_id:
            request_found = req
            break
    
    if not request_found:
        return jsonify({"error": "Request not found"}), 404
    
    if request_found["created_by_id"] == user["id"]:
        return jsonify({"error": "Cannot offer help to your own request"}), 400
    
    request_category = request_found.get("category", "General")
    if request_category not in user.get("skills", []):
        return jsonify({"error": f"You haven't listed '{request_category}' as one of your skills"}), 400
    
    for offer in request_found["offers"]:
        if offer["user_id"] == user["id"]:
            return jsonify({"error": "Already offered help"}), 400
    
    data = request.json or {}
    
    new_offer = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "username": user["username"],
        "address": user["address"],
        "message": data.get("message", "I can help with this!"),
        "status": "pending",
        "created_at": datetime.now().isoformat(),
        "user_rating": user.get("rating", 5.0)
    }
    
    request_found["offers"].append(new_offer)
    request_found["status"] = "offer_received"
    user["helps_given"] = user.get("helps_given", 0) + 1
    
    save_db(db)
    
    return jsonify({"success": True})

@app.route("/api/requests/<request_id>/accept/<offer_id>", methods=["POST"])
def accept_offer(request_id, offer_id):
    if "user_id" not in session:
        return jsonify({"error": "Please login first"}), 401
    
    db = load_db()
    
    request_found = None
    for req in db["requests"]:
        if req["id"] == request_id:
            request_found = req
            break
    
    if not request_found:
        return jsonify({"error": "Request not found"}), 404
    
    if request_found["created_by_id"] != session["user_id"]:
        return jsonify({"error": "Not your request"}), 403
    
    for offer in request_found["offers"]:
        if offer["id"] == offer_id:
            for o in request_found["offers"]:
                o["status"] = "rejected"
            
            offer["status"] = "accepted"
            request_found["status"] = "completed"
            request_found["completion_message"] = f"Help accepted from {offer['username']} ({offer['address']})! 🎉"
            
            for helper in db["users"]:
                if helper["id"] == offer["user_id"]:
                    helper["credits"] = helper.get("credits", 0) + 1
                    helper["total_transactions"] = helper.get("total_transactions", 0) + 1
                    break
            
            for creator in db["users"]:
                if creator["id"] == session["user_id"]:
                    creator["total_transactions"] = creator.get("total_transactions", 0) + 1
                    break
            
            save_db(db)
            return jsonify({"success": True})
    
    return jsonify({"error": "Offer not found"}), 404

# ---------- NOTIFICATIONS ----------
@app.route("/api/notifications", methods=["GET"])
def notifications():
    if "user_id" not in session:
        return jsonify({"notifications": []})
    
    db = load_db()
    user_id = session["user_id"]
    
    notes = []
    for req in db["requests"]:
        if req["created_by_id"] == user_id and req["completion_message"]:
            notes.append(req["completion_message"])
    
    for req in db["requests"]:
        if req["status"] == "open" and user_id in req.get("skill_match", []):
            notes.append(f"📢 New request in '{req['category']}' matches your skills: {req['title']}")
    
    return jsonify({"notifications": notes})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print("=" * 50)
    print("✅ SkillSwap v2.0 is running!")
    print(f"🌐 Production Mode | Port: {port}")
    print("🎁 NEW USERS GET 3 FREE CREDITS!")
    print("=" * 50)
    app.run(host="0.0.0.0", port=port, debug=False)