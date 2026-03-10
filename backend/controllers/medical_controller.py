import os
import uuid
from datetime import datetime
from flask import request, jsonify
from werkzeug.utils import secure_filename
from boto3.dynamodb.conditions import Key

from backend.config.db import (
    medical_records_table, patients_table, notifications_table
)
from backend.models.medical_record_model import medical_record_schema
from backend.models.notification_model import notification_schema
from backend.utils.helpers import format_doc, format_docs

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)
))), "uploads")

ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "doc", "docx"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def upload_medical_record(current_user):
    """Upload a medical record/report."""
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({"error": f"Allowed file types: {ALLOWED_EXTENSIONS}"}), 400

    record_type = request.form.get("recordType", "report")
    title = request.form.get("title", "Medical Record")
    description = request.form.get("description", "")
    patient_id = request.form.get("patientId", "")

    # Determine upload subfolder
    subfolder = "prescriptions" if record_type == "prescription" else "reports"
    upload_path = os.path.join(UPLOAD_FOLDER, subfolder)
    os.makedirs(upload_path, exist_ok=True)

    # Save file
    filename = secure_filename(
        f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{file.filename}"
    )
    filepath = os.path.join(upload_path, filename)
    file.save(filepath)

    try:
        # Determine patient
        if current_user["role"] == "patient":
            pat_response = patients_table.query(
                KeyConditionExpression=Key("userId").eq(current_user["userId"])
            )
            if pat_response["Items"]:
                patient_id = pat_response["Items"][0]["patientId"]
            else:
                patient_id = current_user["userId"]
            doctor_id = None
        else:
            doctor_id = current_user["userId"]

        record_id = str(uuid.uuid4())
        record = medical_record_schema(
            patient_id=patient_id,
            record_type=record_type,
            title=title,
            description=description,
            file_path=f"/uploads/{subfolder}/{filename}",
            doctor_id=doctor_id
        )
        record["recordId"] = record_id

        medical_records_table.put_item(Item=record)

        # Notify patient if doctor uploaded
        if current_user["role"] == "doctor" and patient_id:
            pat_response = patients_table.query(
                KeyConditionExpression=Key("patientId").eq(patient_id)
            )
            if pat_response["Items"]:
                patient = pat_response["Items"][0]
                notif_id = str(uuid.uuid4())
                notif = notification_schema(
                    user_id=patient["userId"],
                    message=f"📋 New {record_type} uploaded: {title}",
                    notif_type="prescription"
                )
                notif["notificationId"] = notif_id
                notifications_table.put_item(Item=notif)

        return jsonify({
            "message": "Record uploaded successfully",
            "recordId": record_id
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def get_medical_records(current_user):
    """Get medical records (timeline) for a patient."""
    patient_id = request.args.get("patientId", "")

    try:
        if current_user["role"] == "patient":
            pat_response = patients_table.query(
                KeyConditionExpression=Key("userId").eq(current_user["userId"])
            )
            if pat_response["Items"]:
                patient_id = pat_response["Items"][0]["patientId"]

        if not patient_id:
            return jsonify({"error": "Patient ID required"}), 400

        records_response = medical_records_table.query(
            KeyConditionExpression=Key("patientId").eq(patient_id)
        )

        records = records_response.get("Items", [])
        
        # Sort by createdAt descending
        records = sorted(records, key=lambda x: x.get("createdAt", ""), reverse=True)

        return jsonify({"records": records}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def get_record_by_id(current_user, record_id):
    """Get a specific medical record."""
    try:
        # Scan for record (DynamoDB doesn't support direct name query without GSI)
        response = medical_records_table.scan(
            FilterExpression="recordId = :rid"
        )
        
        record = None
        for item in response.get("Items", []):
            if item.get("recordId") == record_id:
                record = item
                break
        
        if not record:
            return jsonify({"error": "Record not found"}), 404

        return jsonify({"record": record}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 400
