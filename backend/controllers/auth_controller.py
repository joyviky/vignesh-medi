import jwt
import os
import bcrypt
import uuid
from datetime import datetime, timedelta
from flask import request, jsonify
from dotenv import load_dotenv
from boto3.dynamodb.conditions import Key

from backend.config.db import users_table, doctors_table, patients_table
from backend.models.user_model import user_schema
from backend.models.doctor_model import doctor_schema
from backend.models.patient_model import patient_schema
from backend.utils.helpers import format_user

load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY", "medtrack-secret")
JWT_EXPIRATION = int(os.getenv("JWT_EXPIRATION_HOURS", 24))


def register():
    """Register a new user (patient or doctor)."""
    data = request.get_json()

    required = ["email", "password", "fullName", "role"]
    for field in required:
        if field not in data:
            return jsonify({"error": f"'{field}' is required"}), 400

    if data["role"] not in ["patient", "doctor"]:
        return jsonify({"error": "Role must be 'patient' or 'doctor'"}), 400

    # Check if user already exists using GSI
    try:
        response = users_table.query(
            IndexName="email-index",
            KeyConditionExpression=Key("email").eq(data["email"])
        )
        if response.get("Items"):
            return jsonify({"error": "Email already registered"}), 409
    except Exception as e:
        print(f"Error checking user: {e}")

    # Hash password
    hashed = bcrypt.hashpw(data["password"].encode("utf-8"), bcrypt.gensalt())
    user_id = str(uuid.uuid4())

    user = user_schema(
        email=data["email"],
        password_hash=hashed.decode("utf-8"),
        role=data["role"],
        full_name=data["fullName"],
        phone=data.get("phone", "")
    )
    user["userId"] = user_id

    # Save user
    try:
        users_table.put_item(Item=user)
    except Exception as e:
        return jsonify({"error": f"Error registering user: {str(e)}"}), 500

    # Create role-specific profile
    if data["role"] == "doctor":
        doctor_id = str(uuid.uuid4())
        doctor = doctor_schema(
            user_id=user_id,
            specialization=data.get("specialization", "General Physician"),
            qualification=data.get("qualification", ""),
            experience_years=data.get("experienceYears", 0),
            consultation_fee=data.get("consultationFee", 500),
            bio=data.get("bio", "")
        )
        doctor["doctorId"] = doctor_id
        try:
            doctors_table.put_item(Item=doctor)
        except Exception as e:
            return jsonify({"error": f"Error creating doctor profile: {str(e)}"}), 500
    else:
        patient_id = str(uuid.uuid4())
        patient = patient_schema(
            user_id=user_id,
            date_of_birth=data.get("dateOfBirth", ""),
            gender=data.get("gender", ""),
            blood_group=data.get("bloodGroup", ""),
            address=data.get("address", "")
        )
        patient["patientId"] = patient_id
        try:
            patients_table.put_item(Item=patient)
        except Exception as e:
            return jsonify({"error": f"Error creating patient profile: {str(e)}"}), 500

    # Generate token
    token = jwt.encode(
        {
            "userId": user_id,
            "role": data["role"],
            "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRATION)
        },
        SECRET_KEY,
        algorithm="HS256"
    )

    return jsonify({
        "message": "Registration successful",
        "token": token,
        "user": {
            "id": user_id,
            "email": data["email"],
            "fullName": data["fullName"],
            "role": data["role"]
        }
    }), 201


def login():
    """Authenticate user and return JWT."""
    data = request.get_json()

    if not data or "email" not in data or "password" not in data:
        return jsonify({"error": "Email and password are required"}), 400

    try:
        # Query using email GSI
        response = users_table.query(
            IndexName="email-index",
            KeyConditionExpression=Key("email").eq(data["email"])
        )
        user = response.get("Items", [None])[0] if response.get("Items") else None
    except Exception as e:
        return jsonify({"error": f"Database error: {str(e)}"}), 500

    if not user:
        return jsonify({"error": "Invalid email or password"}), 401

    if not bcrypt.checkpw(data["password"].encode("utf-8"),
                          user["password"].encode("utf-8")):
        return jsonify({"error": "Invalid email or password"}), 401

    user_id = user["userId"]

    token = jwt.encode(
        {
            "userId": user_id,
            "role": user["role"],
            "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRATION)
        },
        SECRET_KEY,
        algorithm="HS256"
    )

    # Get profile info
    profile = None
    if user["role"] == "doctor":
        try:
            doc_response = doctors_table.query(
                KeyConditionExpression=Key("userId").eq(user_id)
            )
            profile = doc_response.get("Items", [None])[0] if doc_response.get("Items") else None
        except:
            pass
    elif user["role"] == "patient":
        try:
            pat_response = patients_table.query(
                KeyConditionExpression=Key("userId").eq(user_id)
            )
            profile = pat_response.get("Items", [None])[0] if pat_response.get("Items") else None
        except:
            pass

    return jsonify({
        "message": "Login successful",
        "token": token,
        "user": {
            "id": user_id,
            "email": user["email"],
            "fullName": user["fullName"],
            "role": user["role"],
            "profile": profile
        }
    }), 200


def get_profile(current_user):
    """Get current user's profile."""
    user_id = current_user["userId"]
    role = current_user["role"]

    profile = None
    try:
        if role == "doctor":
            doc_response = doctors_table.query(
                KeyConditionExpression=Key("userId").eq(user_id)
            )
            profile = doc_response.get("Items", [None])[0] if doc_response.get("Items") else None
        elif role == "patient":
            pat_response = patients_table.query(
                KeyConditionExpression=Key("userId").eq(user_id)
            )
            profile = pat_response.get("Items", [None])[0] if pat_response.get("Items") else None
    except Exception as e:
        print(f"Error getting profile: {e}")

    return jsonify({
        "user": format_user(current_user),
        "profile": profile
    }), 200

