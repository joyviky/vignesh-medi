from datetime import datetime
from flask import request, jsonify
from boto3.dynamodb.conditions import Key, Attr
import uuid

from backend.config.db import (
    appointments_table, doctors_table, patients_table,
    users_table, notifications_table, reviews_table
)
from backend.models.appointment_model import appointment_schema
from backend.models.notification_model import notification_schema
from backend.models.review_model import review_schema
from backend.utils.helpers import format_doc, format_docs


def book_appointment(current_user):
    """Patient books an appointment."""
    data = request.get_json()

    required = ["doctorId", "date", "timeSlot"]
    for field in required:
        if field not in data:
            return jsonify({"error": f"'{field}' is required"}), 400

    try:
        # Find doctor by doctorId
        doc_response = doctors_table.query(
            KeyConditionExpression=Key("doctorId").eq(data["doctorId"])
        )
        
        if not doc_response["Items"]:
            return jsonify({"error": "Doctor not found"}), 404

        doctor = doc_response["Items"][0]

        # Check slot availability
        appt_response = appointments_table.scan(
            FilterExpression=Attr("doctorId").eq(data["doctorId"]) & 
                           Attr("date").eq(data["date"]) &
                           Attr("timeSlot").eq(data["timeSlot"]) &
                           Attr("status").is_in(["pending", "approved"])
        )

        if appt_response["Items"]:
            return jsonify({"error": "This time slot is already booked"}), 409

        # Get patient profile
        patient_response = patients_table.query(
            KeyConditionExpression=Key("userId").eq(current_user["userId"])
        )
        patient_id = patient_response["Items"][0]["patientId"] if patient_response["Items"] else current_user["userId"]

        # Get doctor user info
        doctor_response = users_table.query(
            KeyConditionExpression=Key("userId").eq(doctor["userId"])
        )
        doctor_user = doctor_response["Items"][0] if doctor_response["Items"] else None
        doctor_name = doctor_user.get("fullName", "") if doctor_user else ""

        appointment_id = str(uuid.uuid4())
        appointment = appointment_schema(
            patient_id=patient_id,
            doctor_id=data["doctorId"],
            date=data["date"],
            time_slot=data["timeSlot"],
            reason=data.get("reason", ""),
            is_emergency=data.get("isEmergency", False)
        )
        appointment["appointmentId"] = appointment_id
        appointment["doctorName"] = doctor_name
        appointment["patientName"] = current_user.get("fullName", "")
        appointment["specialization"] = doctor.get("specialization", "")

        appointments_table.put_item(Item=appointment)

        # Notify doctor
        if doctor_user:
            notif_type = "emergency" if data.get("isEmergency") else "appointment"
            prefix = "🚨 EMERGENCY: " if data.get("isEmergency") else ""
            notif_id = str(uuid.uuid4())
            notif = notification_schema(
                user_id=doctor["userId"],
                message=f"{prefix}New appointment request from {current_user['fullName']} on {data['date']} at {data['timeSlot']}",
                notif_type=notif_type
            )
            notif["notificationId"] = notif_id
            notifications_table.put_item(Item=notif)

        return jsonify({
            "message": "Appointment booked successfully",
            "appointmentId": appointment_id
        }), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def get_patient_appointments(current_user):
    """Get all appointments for a patient."""
    try:
        user_id = current_user["userId"]
        status = request.args.get("status", "")

        # Get patient's patientId
        patient_response = patients_table.query(
            KeyConditionExpression=Key("userId").eq(user_id)
        )
        patient_id = patient_response["Items"][0]["patientId"] if patient_response["Items"] else user_id

        # Query appointments by patientId
        appt_response = appointments_table.query(
            KeyConditionExpression=Key("patientId").eq(patient_id)
        )
        
        appointments = appt_response.get("Items", [])

        # Filter by status if provided
        if status:
            appointments = [a for a in appointments if a.get("status") == status]

        # Sort by date descending
        appointments = sorted(appointments, key=lambda x: x.get("date", ""), reverse=True)

        # Enrich with doctor info
        for appt in appointments:
            doc_response = doctors_table.query(
                KeyConditionExpression=Key("doctorId").eq(appt["doctorId"])
            )
            if doc_response["Items"]:
                doc = doc_response["Items"][0]
                user_response = users_table.query(
                    KeyConditionExpression=Key("userId").eq(doc["userId"])
                )
                if user_response["Items"]:
                    user = user_response["Items"][0]
                    appt["doctorName"] = user.get("fullName", appt.get("doctorName", ""))
                appt["specialization"] = doc.get("specialization", appt.get("specialization", ""))

        return jsonify({"appointments": appointments}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def get_doctor_appointments(current_user):
    """Get all appointments for a doctor."""
    try:
        user_id = current_user["userId"]
        status = request.args.get("status", "")
        date = request.args.get("date", "")

        # Get doctor info
        doctor_response = doctors_table.query(
            KeyConditionExpression=Key("userId").eq(user_id)
        )
        doctor_id = doctor_response["Items"][0]["doctorId"] if doctor_response["Items"] else None

        if not doctor_id:
            return jsonify({"error": "Doctor profile not found"}), 404

        # Scan appointments table for this doctorId
        appt_response = appointments_table.scan(
            FilterExpression=Attr("doctorId").eq(doctor_id)
        )

        appointments = appt_response.get("Items", [])

        # Filter by status if provided
        if status:
            appointments = [a for a in appointments if a.get("status") == status]

        # Filter by date if provided
        if date:
            appointments = [a for a in appointments if a.get("date") == date]

        # Sort by date descending
        appointments = sorted(appointments, key=lambda x: x.get("date", ""), reverse=True)

        # Enrich with patient info
        for appt in appointments:
            pat_response = patients_table.query(
                KeyConditionExpression=Key("patientId").eq(appt["patientId"])
            )
            if pat_response["Items"]:
                pat = pat_response["Items"][0]
                user_response = users_table.query(
                    KeyConditionExpression=Key("userId").eq(pat["userId"])
                )
                if user_response["Items"]:
                    user = user_response["Items"][0]
                    appt["patientName"] = user.get("fullName", appt.get("patientName", ""))
                
                appt["patientAlerts"] = []
                if pat.get("allergies"):
                    appt["patientAlerts"].extend([f"Allergic to {a}" for a in pat["allergies"]])
                if pat.get("conditions"):
                    appt["patientAlerts"].extend(pat["conditions"])

        return jsonify({"appointments": appointments}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def update_appointment_status(current_user):
    """Doctor updates appointment status."""
    data = request.get_json()

    if "appointmentId" not in data or "status" not in data:
        return jsonify({"error": "appointmentId and status are required"}), 400

    valid_statuses = ["approved", "completed", "cancelled", "prescription_uploaded"]
    if data["status"] not in valid_statuses:
        return jsonify({"error": f"Status must be one of: {valid_statuses}"}), 400

    try:
        # Find appointment
        appt_response = appointments_table.scan(
            FilterExpression=Attr("appointmentId").eq(data["appointmentId"])
        )

        if not appt_response["Items"]:
            return jsonify({"error": "Appointment not found"}), 404

        appointment = appt_response["Items"][0]

        update_expr = "SET #status = :status, updatedAt = :updated"
        expr_attr_vals = {
            ":status": data["status"],
            ":updated": datetime.utcnow()
        }
        expr_attr_names = {"#status": "status"}

        if "notes" in data:
            update_expr += ", notes = :notes"
            expr_attr_vals[":notes"] = data["notes"]
        
        if "prescription" in data:
            update_expr += ", prescription = :prescrip"
            expr_attr_vals[":prescrip"] = data["prescription"]

        appointments_table.update_item(
            Key={"patientId": appointment["patientId"], "appointmentId": data["appointmentId"]},
            UpdateExpression=update_expr,
            ExpressionAttributeValues=expr_attr_vals,
            ExpressionAttributeNames=expr_attr_names
        )

        # Notify patient
        patient_response = patients_table.query(
            KeyConditionExpression=Key("patientId").eq(appointment["patientId"])
        )
        if patient_response["Items"]:
            patient = patient_response["Items"][0]
            status_messages = {
                "approved": "✅ Your appointment has been approved",
                "completed": "✅ Your appointment is marked as completed",
                "cancelled": "❌ Your appointment has been cancelled",
                "prescription_uploaded": "📋 A prescription has been uploaded for your appointment"
            }
            notif_id = str(uuid.uuid4())
            notif = notification_schema(
                user_id=patient["userId"],
                message=f"{status_messages.get(data['status'], 'Appointment updated')} on {appointment['date']} at {appointment['timeSlot']}",
                notif_type="appointment"
            )
            notif["notificationId"] = notif_id
            notifications_table.put_item(Item=notif)

        return jsonify({"message": f"Appointment {data['status']} successfully"}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def get_appointment_details(current_user, appointment_id):
    """Get details of a specific appointment."""
    try:
        # Find appointment
        appt_response = appointments_table.scan(
            FilterExpression=Attr("appointmentId").eq(appointment_id)
        )

        if not appt_response["Items"]:
            return jsonify({"error": "Appointment not found"}), 404

        appointment = appt_response["Items"][0]

        # Add doctor info
        doc_response = doctors_table.query(
            KeyConditionExpression=Key("doctorId").eq(appointment["doctorId"])
        )
        if doc_response["Items"]:
            doc = doc_response["Items"][0]
            user_response = users_table.query(
                KeyConditionExpression=Key("userId").eq(doc["userId"])
            )
            if user_response["Items"]:
                user = user_response["Items"][0]
                appointment["doctorName"] = user.get("fullName", "")
            appointment["specialization"] = doc.get("specialization", "")
            appointment["consultationFee"] = doc.get("consultationFee", 0)

        # Add patient info
        pat_response = patients_table.query(
            KeyConditionExpression=Key("patientId").eq(appointment["patientId"])
        )
        if pat_response["Items"]:
            pat = pat_response["Items"][0]
            user_response = users_table.query(
                KeyConditionExpression=Key("userId").eq(pat["userId"])
            )
            if user_response["Items"]:
                user = user_response["Items"][0]
                appointment["patientName"] = user.get("fullName", "")
            
            appointment["healthAlerts"] = []
            if pat.get("allergies"):
                appointment["healthAlerts"].extend([f"⚠ Allergic to {a}" for a in pat["allergies"]])
            if pat.get("conditions"):
                appointment["healthAlerts"].extend([f"⚠ Has {c}" for c in pat["conditions"]])

        return jsonify({"appointment": appointment}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 400


def emergency_booking(current_user):
    """Find next available doctor for emergency."""
    data = request.get_json() or {}
    specialization = data.get("specialization", "")

    try:
        # Get all approved doctors
        doc_response = doctors_table.scan(
            FilterExpression=Attr("isApproved").eq(True) | Attr("isApproved").not_exists()
        )

        doctors = doc_response.get("Items", [])

        # Filter by specialization if provided
        if specialization:
            doctors = [d for d in doctors if specialization.lower() in d.get("specialization", "").lower()]

        if not doctors:
            return jsonify({"error": "No doctors available for emergency"}), 404

        today = datetime.utcnow().strftime("%Y-%m-%d")
        best_doctor = None
        min_appointments = float("inf")

        # Count appointments for each doctor today
        for doc in doctors:
            appt_response = appointments_table.scan(
                FilterExpression=Attr("doctorId").eq(doc["doctorId"]) &
                               Attr("date").eq(today) &
                               Attr("status").is_in(["pending", "approved"])
            )
            count = len(appt_response.get("Items", []))
            
            if count < min_appointments:
                min_appointments = count
                best_doctor = doc

        if not best_doctor:
            return jsonify({"error": "No doctors available for emergency"}), 404

        # Get doctor user info
        user_response = users_table.query(
            KeyConditionExpression=Key("userId").eq(best_doctor["userId"])
        )
        user = user_response["Items"][0] if user_response["Items"] else None
        if user:
            best_doctor["fullName"] = user.get("fullName", "")

        return jsonify({
            "message": "Emergency doctor found",
            "doctor": best_doctor,
            "todayAppointments": min_appointments
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def add_review(current_user):
    """Patient adds a review for a doctor."""
    data = request.get_json()

    required = ["doctorId", "rating"]
    for field in required:
        if field not in data:
            return jsonify({"error": f"'{field}' is required"}), 400

    try:
        patient_response = patients_table.query(
            KeyConditionExpression=Key("userId").eq(current_user["userId"])
        )
        
        if not patient_response["Items"]:
            return jsonify({"error": "Patient profile not found"}), 404

        patient = patient_response["Items"][0]

        # Check if patient had a completed appointment with this doctor
        appt_response = appointments_table.scan(
            FilterExpression=Attr("patientId").eq(patient["patientId"]) &
                           Attr("doctorId").eq(data["doctorId"]) &
                           Attr("status").is_in(["completed", "prescription_uploaded"])
        )

        if not appt_response["Items"]:
            return jsonify({"error": "You can only review doctors after a completed appointment"}), 403

        # Create review
        review_id = str(uuid.uuid4())
        review = review_schema(
            patient_id=patient["patientId"],
            doctor_id=data["doctorId"],
            rating=data["rating"],
            comment=data.get("comment", "")
        )
        review["reviewId"] = review_id

        reviews_table.put_item(Item=review)

        # Update doctor's average rating
        reviews_response = reviews_table.query(
            KeyConditionExpression=Key("doctorId").eq(data["doctorId"])
        )
        all_reviews = reviews_response.get("Items", [])
        
        if all_reviews:
            avg = sum(r.get("rating", 0) for r in all_reviews) / len(all_reviews)
            
            # Update doctor
            doc_response = doctors_table.query(
                KeyConditionExpression=Key("doctorId").eq(data["doctorId"])
            )
            if doc_response["Items"]:
                doc = doc_response["Items"][0]
                doctors_table.update_item(
                    Key={"userId": doc["userId"], "doctorId": data["doctorId"]},
                    UpdateExpression="SET avgRating = :avg, totalReviews = :count",
                    ExpressionAttributeValues={
                        ":avg": round(avg, 1),
                        ":count": len(all_reviews)
                    }
                )

        return jsonify({"message": "Review added successfully"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500
