import os
import re
import json
import datetime
import pandas as pd
from functools import wraps
from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
import jwt
from random import choice
from argon2 import PasswordHasher
from rapidfuzz import process, fuzz
from sentence_transformers import SentenceTransformer
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity


# config
EMBEDDING_MODEL = SentenceTransformer("all-MiniLM-L6-v2")
INTERNSHIP_EMB = None  # to store precomputed embeddings
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EMB_PATH = os.path.join(BASE_DIR, "data", "internship_embeddings.npy")
CSV_PATH = os.environ.get("INTERNSHIP_CSV", os.path.join(BASE_DIR, "data", "internships_clean.csv"))
TOP_N_DEFAULT = 5
JWT_SECRET = os.environ.get("JWT_SECRET", "super_secret_change_me")
JWT_ALGO = "HS256"
JWT_EXPIRES_MINUTES = int(os.environ.get("JWT_EXPIRES_MINUTES", "60"))

# load synonyms and chatbot data
from data.synonyms import SKILL_SYNONYMS, EDU_SYNONYMS
with open(os.path.join(BASE_DIR, "data", "chatbot_data.json"), "r", encoding="utf-8") as f:
    CHATBOT_JSON = json.load(f)
PM_ANSWERS = CHATBOT_JSON.get("pm_answers", {})
GENERIC_ANSWERS = CHATBOT_JSON.get("generic_answers", {})
CHATBOT_FALLBACKS = CHATBOT_JSON.get("fallbacks", [
    "Hmm, can you clarify your question?",
    "I'm here to help! Could you rephrase that?",
    "Sorry, I don't understand fully. Can you ask differently?",
    "Interesting! Ask about the PM Internship scheme."
])

# flask + db + auth
app = Flask(__name__)
CORS(app, origins=["http://127.0.0.1:5501", "http://localhost:5500"],
     methods=["GET","POST","PUT","DELETE","OPTIONS"],
     allow_headers=["Content-Type","Authorization"], supports_credentials=True)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///internships_auth.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)
ph = PasswordHasher()

# normalization & synonym maps
def normalize_text(s):
    if not s: return ""
    s = str(s).lower()
    s = re.sub(r"[^a-z0-9 ,\-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s

def _canonical(s):
    return normalize_text(s).strip()

SKILL_SYNONYMS = { _canonical(k): _canonical(v) for k, v in SKILL_SYNONYMS.items() }
EDU_SYNONYMS = { _canonical(k): _canonical(v) for k, v in EDU_SYNONYMS.items() }

def normalize_skills(skill_text):
    """Return canonical skill tokens as list."""
    if isinstance(skill_text, list):
        s = ", ".join(str(x) for x in skill_text)
    else:
        s = str(skill_text or "")
    s = normalize_text(s)
    parts = re.split(r"[,\|/]+|\band\b", s)
    out = []
    for p in parts:
        p = p.strip()
        if not p: continue
        mapped = SKILL_SYNONYMS.get(_canonical(p), _canonical(p))
        out.append(mapped)
    return list(dict.fromkeys(out))

def normalize_education(edu_text):
    """Return canonical education tokens as list."""
    if isinstance(edu_text, list):
        s = ", ".join(str(x) for x in edu_text)
    else:
        s = str(edu_text or "")
    s = s.lower()
    parts = re.split(r"[,\|/]+", s)
    out = []
    for p in parts:
        p = p.strip()
        if not p: continue
        mapped = EDU_SYNONYMS.get(_canonical(p), _canonical(p))
        out.append(mapped)
    return list(dict.fromkeys(out))

EDUCATION_RANK = {
    "highschool": 0,
    "bachelor": 1,
    "bachelor of technology": 1,
    "bachelor of engineering": 1,
    "bachelor of law": 1,
    "master": 2,
    "master of science": 2,
    "master of technology": 2,
    "master of engineering": 2,
    "master of business administration": 2,
    "phd": 4,
}

def education_level_rank(edu):
    if not edu: return 0
    can = _canonical(edu)
    if can in EDUCATION_RANK: return EDUCATION_RANK[can]
    for k, v in EDUCATION_RANK.items():
        if k in can or can in k: return v
    return 0

# models 
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)

class Profile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    skills = db.Column(db.String(1000))
    interests = db.Column(db.String(500))
    education = db.Column(db.String(500))
    location = db.Column(db.String(300))
    updated_at = db.Column(db.DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

with app.app_context():
    db.create_all()

# JWT helpers
def create_access_token(payload, expires_minutes=JWT_EXPIRES_MINUTES):
    to_encode = payload.copy()
    expire = datetime.datetime.utcnow() + datetime.timedelta(minutes=expires_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGO)

def decode_token(token):
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
    except jwt.ExpiredSignatureError:
        return {"error": "token_expired"}
    except Exception as e:
        return {"error": "invalid_token", "detail": str(e)}

def jwt_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return jsonify({"error":"missing_authorization"}), 401
        token = auth.split(" ",1)[1].strip()
        decoded = decode_token(token)
        if isinstance(decoded, dict) and decoded.get("error"):
            return jsonify({"error": decoded.get("error"), "detail": decoded.get("detail","")}), 401
        request.jwt_payload = decoded
        return f(*args, **kwargs)
    return wrapper

#  load internships & index 
INTERN_DF = pd.DataFrame()

def load_internships_embeddings(csv_path=CSV_PATH):
    """
    Loads CSV, builds combined text column, then tries to load precomputed embeddings.
    If EMB_PATH missing or wrong shape, compute embeddings, normalize rows, save as .npy.
    """
    global INTERN_DF, INTERNSHIP_EMB
    if not os.path.exists(csv_path):
        print(f"⚠️ CSV not found at {csv_path}.")
        INTERN_DF = pd.DataFrame(columns=["title","skills","sector","location","description","education_requirement","date_posted","id"])
        INTERNSHIP_EMB = None
        return

    df = pd.read_csv(csv_path).fillna("")

    def _combined(row):
        skills = " ".join(normalize_skills(row.get("skills","")))
        edu = " ".join(normalize_education(row.get("education_requirement","")))
        return normalize_text(f"{row.get('title','')} {skills} {row.get('sector','')} {row.get('description','')} {edu}")

    df["combined"] = df.apply(_combined, axis=1)
    INTERN_DF = df.reset_index(drop=True)

    # try to load existing file
    if os.path.exists(EMB_PATH):
        try:
            loaded = np.load(EMB_PATH, allow_pickle=False)
            print(f"DEBUG: found embeddings file {EMB_PATH}, shape={loaded.shape}, dtype={loaded.dtype}")
            # check shape: must be (n_rows, dim)
            if loaded.ndim == 2 and loaded.shape[0] == len(INTERN_DF):
                INTERNSHIP_EMB = loaded.astype(np.float32)
                # ensure normalized
                norms = np.linalg.norm(INTERNSHIP_EMB, axis=1, keepdims=True)
                norms[norms == 0] = 1.0
                INTERNSHIP_EMB = INTERNSHIP_EMB / norms
                print(f"✅ Loaded embeddings from {EMB_PATH} (n={len(INTERN_DF)}, dim={INTERNSHIP_EMB.shape[1]})")
                return
            else:
                print("WARNING: embeddings file shape mismatch or not 2D -> will recompute embeddings.")
        except Exception as e:
            print("WARNING: could not load embeddings file (will recompute):", e)

    # compute embeddings fresh
    if len(INTERN_DF) > 0:
        print("INFO: computing embeddings for internships (this may take a bit)...")
        emb = EMBEDDING_MODEL.encode(
            INTERN_DF["combined"].tolist(),
            batch_size=32,
            convert_to_numpy=True
        )
        emb = np.asarray(emb, dtype=np.float32)
        # normalize rows to unit vectors (prevents zero-dot issues)
        norms = np.linalg.norm(emb, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        emb = emb / norms
        INTERNSHIP_EMB = emb
        try:
            np.save(EMB_PATH, INTERNSHIP_EMB)
            print(f"✅ Computed and saved embeddings to {EMB_PATH} (n={len(INTERN_DF)}, dim={INTERNSHIP_EMB.shape[1]})")
        except Exception as e:
            print("Warning: could not save embeddings:", e)
    else:
        INTERNSHIP_EMB = None
        print("INFO: CSV had 0 rows; no embeddings computed.")

load_internships_embeddings()

# recommendation 
def _is_blank_requirement(val):
    if val is None: return True
    try:
        if pd.isna(val): return True
        
    except Exception:
        pass
    s = str(val).strip().lower()
    return s in ("", "nan", "none", "n/a", '""', "null")

def local_recommendation_embeddings(user_profile, top_n=5):
    """
    Pure embedding-based recommender (no boosts).
    - match_percent = cosine_similarity * 100 (range -100 .. 100)
    - Returns list of top_n items with similarity and match_percent.
    """
    if INTERN_DF.empty or INTERNSHIP_EMB is None:
        print("DEBUG: No internships or embeddings loaded.")
        return []

    # ensure emb is a numeric 2D array
    emb = INTERNSHIP_EMB
    try:
        emb = np.asarray(emb, dtype=np.float32)
        if emb.ndim == 1 and emb.dtype == object:
            emb = np.vstack(list(emb)).astype(np.float32)
    except Exception as e:
        print("ERROR: could not coerce INTERNSHIP_EMB to numeric 2D array:", e)
        return []

    # build user query text
    raw_skills = user_profile.get("skills", "") or ""
    raw_interests = user_profile.get("interests", "") or user_profile.get("sector", "") or ""
    raw_text = normalize_text(f"{raw_skills} {raw_interests}").strip()
    if not raw_text:
        print("DEBUG: user_profile text is empty after normalization -> returning []")
        return []

    # encode user vector and normalize
    try:
        user_vec = EMBEDDING_MODEL.encode([raw_text], convert_to_numpy=True)
        user_vec = np.asarray(user_vec, dtype=np.float32).reshape(1, -1)
        u_norm = np.linalg.norm(user_vec)
        if u_norm == 0:
            print("DEBUG: user_vec norm is zero -> returning []")
            return []
        user_vec = user_vec / u_norm
    except Exception as e:
        print("ERROR: failed encoding user text:", e)
        return []

    # ensure emb rows normalized (safe-guard)
    emb_norms = np.linalg.norm(emb, axis=1, keepdims=True)
    emb_norms[emb_norms == 0] = 1.0
    emb_unit = emb / emb_norms

    # compute dot-product (cosine because both are unit)
    sims = (emb_unit @ user_vec.T).flatten()
    sims = np.clip(sims, -1.0, 1.0)

    # debug print top stats
    try:
        print("DEBUG: sims stats -> min, max, mean:", float(sims.min()), float(sims.max()), float(sims.mean()))
        print("DEBUG: first 10 sims:", sims[:10])
    except Exception:
        pass

    # education filter
    user_edu = set(normalize_education(user_profile.get("education", "")))

    candidates = []
    for idx, sim in enumerate(sims):
        row = INTERN_DF.iloc[idx]
        raw_req = row.get("education_requirement")
        has_req = not _is_blank_requirement(raw_req)
        required_set = set(normalize_education(raw_req)) if has_req else set()

        if user_edu:
            if has_req and not (user_edu & required_set):
                continue
        else:
            if has_req:
                continue

        candidates.append((idx, float(sim)))

    if not candidates:
        print("DEBUG: No candidates after education filter.")
        return []

    candidates.sort(key=lambda x: x[1], reverse=True)
    top = candidates[:top_n]

    results = []
    for idx, sim in top:
        row = INTERN_DF.iloc[idx]
        match_percent = round(sim * 100, 1)  # -100 to 100
        try:
            id_val = int(row.get("id"))
        except Exception:
            id_val = None

        results.append({
            "id": id_val,
            "title": str(row.get("title") or "").strip(),
            "skills": str(row.get("skills") or "").strip(),
            "location": str(row.get("location") or "").strip(),
            "sector": str(row.get("sector") or "").strip(),
            "description": str(row.get("description") or "").strip() or "No description provided.",
            "education": "" if _is_blank_requirement(row.get("education_requirement")) else str(row.get("education_requirement")).strip(),
            "match_percent": match_percent,
            "similarity": round(sim, 4),
        })

    return results



#  chatbot
@app.route("/chatbot", methods=["POST"])
def chatbot():
    msg = (request.json.get("message") or "").lower().strip()
    if not msg:
        return jsonify({"reply": "Please type something so I can help."})

    # Combine all entries into one dictionary for matching
    all_qna = {}
    # PM Internship answers
    for key, answer in PM_ANSWERS.items():
        all_qna[key.lower()] = answer
    # Generic answers
    for key, answer in GENERIC_ANSWERS.items():
        all_qna[key.lower()] = answer
    # Site guidance / greetings
    site_guidance = CHATBOT_JSON.get("site_guidance", {})
    for key, answer in site_guidance.items():
        all_qna[key.lower()] = answer

    # Find best fuzzy match
    best_match, score, _ = process.extractOne(msg, all_qna.keys(), scorer=fuzz.token_sort_ratio)
    if score >= 60:  # threshold can be adjusted
        return jsonify({"reply": all_qna[best_match]})

    # fallback
    return jsonify({"reply": choice(CHATBOT_FALLBACKS)})

#  routes 
@app.route("/")
def home(): return "Internship Recommender API running."

@app.route("/signup", methods=["POST"])
def signup():
    data = request.get_json(force=True, silent=True) or {}
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""
    if not username or not password: return jsonify({"error":"username_and_password_required"}), 400
    if User.query.filter_by(username=username).first(): return jsonify({"error":"username_taken"}), 409
    pw_hash = ph.hash(password)
    user = User(username=username, password_hash=pw_hash)
    db.session.add(user); db.session.commit()
    token = create_access_token({"user_id": user.id, "username": user.username})
    return jsonify({"status":"account_created", "access_token": token}), 201

@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(force=True, silent=True) or {}
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""
    user = User.query.filter_by(username=username).first()
    if not user: return jsonify({"error":"invalid_credentials"}), 401
    try: ph.verify(user.password_hash, password)
    except: return jsonify({"error":"invalid_credentials"}), 401
    try:
        if ph.check_needs_rehash(user.password_hash):
            user.password_hash = ph.hash(password); db.session.commit()
    except: pass
    token = create_access_token({"user_id": user.id, "username": user.username})
    return jsonify({"status":"logged_in", "access_token": token}), 200

@app.route("/profile", methods=["GET","POST"])
@jwt_required
def profile():
    payload = request.jwt_payload
    user_id = payload.get("user_id")
    prof = Profile.query.filter_by(user_id=user_id).first()
    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or {}
        def as_str_field(v):
            if isinstance(v, list): return ", ".join(str(x).strip() for x in v if x)
            return str(v) if v else ""
        if not prof:
            prof = Profile(user_id=user_id,
                           skills=as_str_field(data.get("skills")),
                           interests=as_str_field(data.get("interests")),
                           education=as_str_field(data.get("education")),
                           location=as_str_field(data.get("location")))
            db.session.add(prof)
        else:
            prof.skills = as_str_field(data.get("skills", prof.skills))
            prof.interests = as_str_field(data.get("interests", prof.interests))
            prof.education = as_str_field(data.get("education", prof.education))
            prof.location = as_str_field(data.get("location", prof.location))
        db.session.commit()
        return jsonify({"status":"profile_saved","profile":{"skills":prof.skills,"interests":prof.interests,"education":prof.education,"location":prof.location}}), 200
    return jsonify({"profile": None} if not prof else {"profile": {"skills": prof.skills, "interests": prof.interests, "education": prof.education, "location": prof.location}})

@app.route("/recommend", methods=["POST"])
def recommend():
    payload = request.get_json(force=True, silent=True) or {}
    top_n = int(request.args.get("top_n", TOP_N_DEFAULT))
    return jsonify({"recommendations": local_recommendation_embeddings(payload, top_n=top_n)})

@app.route("/recommend_user", methods=["GET"])
@jwt_required
def recommend_user():
    payload = request.jwt_payload
    user_id = payload.get("user_id")
    prof = Profile.query.filter_by(user_id=user_id).first()
    if not prof or not (prof.skills or prof.interests or prof.education or prof.location):
        return jsonify({"recommendations": []}), 200
    profile_dict = {"skills": prof.skills or "", "interests": prof.interests or "", "education": prof.education or "", "location": prof.location or ""}
    return jsonify({"recommendations": local_recommendation_embeddings(profile_dict, top_n=int(request.args.get("top_n",5)))})

@app.route("/reindex", methods=["POST"])
def reindex():
    load_internships_embeddings()
    return jsonify({"status":"reindexed", "n": len(INTERN_DF)})

if __name__ == "__main__":
    print("Starting server on http://127.0.0.1:5000")
    app.run(debug=True)
