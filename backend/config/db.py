import boto3
from dotenv import load_dotenv
import os
from decimal import Decimal

load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
DYNAMODB_TABLE_PREFIX = os.getenv("DYNAMODB_TABLE_PREFIX", "medtrack")

# Initialize DynamoDB resource
dynamodb = boto3.resource(
    'dynamodb',
    region_name=AWS_REGION,
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY")
)

# Table references
users_table = dynamodb.Table(f"{DYNAMODB_TABLE_PREFIX}_users")
doctors_table = dynamodb.Table(f"{DYNAMODB_TABLE_PREFIX}_doctors")
patients_table = dynamodb.Table(f"{DYNAMODB_TABLE_PREFIX}_patients")
appointments_table = dynamodb.Table(f"{DYNAMODB_TABLE_PREFIX}_appointments")
medical_records_table = dynamodb.Table(f"{DYNAMODB_TABLE_PREFIX}_medical_records")
notifications_table = dynamodb.Table(f"{DYNAMODB_TABLE_PREFIX}_notifications")
reviews_table = dynamodb.Table(f"{DYNAMODB_TABLE_PREFIX}_reviews")


def get_db():
    """Return dynamodb resource"""
    return dynamodb


def init_tables():
    """Create DynamoDB tables if they don't exist."""
    try:
        # Users table with userId as HASH key (primary lookup)
        try:
            users_table.load()
        except:
            dynamodb.create_table(
                TableName=f"{DYNAMODB_TABLE_PREFIX}_users",
                KeySchema=[
                    {'AttributeName': 'userId', 'KeyType': 'HASH'},
                ],
                AttributeDefinitions=[
                    {'AttributeName': 'userId', 'AttributeType': 'S'},
                    {'AttributeName': 'email', 'AttributeType': 'S'}
                ],
                GlobalSecondaryIndexes=[
                    {
                        'IndexName': 'email-index',
                        'KeySchema': [
                            {'AttributeName': 'email', 'KeyType': 'HASH'}
                        ],
                        'Projection': {'ProjectionType': 'ALL'}
                    }
                ],
                BillingMode='PAY_PER_REQUEST'
            )
            users_table.wait_until_exists()
            print(f"[OK] Created {DYNAMODB_TABLE_PREFIX}_users table")

        # Doctors table
        try:
            doctors_table.load()
        except:
            dynamodb.create_table(
                TableName=f"{DYNAMODB_TABLE_PREFIX}_doctors",
                KeySchema=[
                    {'AttributeName': 'userId', 'KeyType': 'HASH'},
                    {'AttributeName': 'doctorId', 'KeyType': 'RANGE'}
                ],
                AttributeDefinitions=[
                    {'AttributeName': 'userId', 'AttributeType': 'S'},
                    {'AttributeName': 'doctorId', 'AttributeType': 'S'}
                ],
                BillingMode='PAY_PER_REQUEST'
            )
            doctors_table.wait_until_exists()
            print(f"[OK] Created {DYNAMODB_TABLE_PREFIX}_doctors table")

        # Patients table
        try:
            patients_table.load()
        except:
            dynamodb.create_table(
                TableName=f"{DYNAMODB_TABLE_PREFIX}_patients",
                KeySchema=[
                    {'AttributeName': 'userId', 'KeyType': 'HASH'},
                    {'AttributeName': 'patientId', 'KeyType': 'RANGE'}
                ],
                AttributeDefinitions=[
                    {'AttributeName': 'userId', 'AttributeType': 'S'},
                    {'AttributeName': 'patientId', 'AttributeType': 'S'}
                ],
                BillingMode='PAY_PER_REQUEST'
            )
            patients_table.wait_until_exists()
            print(f"[OK] Created {DYNAMODB_TABLE_PREFIX}_patients table")

        # Appointments table
        try:
            appointments_table.load()
        except:
            dynamodb.create_table(
                TableName=f"{DYNAMODB_TABLE_PREFIX}_appointments",
                KeySchema=[
                    {'AttributeName': 'patientId', 'KeyType': 'HASH'},
                    {'AttributeName': 'appointmentId', 'KeyType': 'RANGE'}
                ],
                AttributeDefinitions=[
                    {'AttributeName': 'patientId', 'AttributeType': 'S'},
                    {'AttributeName': 'appointmentId', 'AttributeType': 'S'},
                    {'AttributeName': 'doctorId', 'AttributeType': 'S'}
                ],
                GlobalSecondaryIndexes=[
                    {
                        'IndexName': 'doctorId-appointmentId-index',
                        'KeySchema': [
                            {'AttributeName': 'doctorId', 'KeyType': 'HASH'},
                            {'AttributeName': 'appointmentId', 'KeyType': 'RANGE'}
                        ],
                        'Projection': {'ProjectionType': 'ALL'}
                    }
                ],
                BillingMode='PAY_PER_REQUEST'
            )
            appointments_table.wait_until_exists()
            print(f"[OK] Created {DYNAMODB_TABLE_PREFIX}_appointments table")

        # Medical Records table
        try:
            medical_records_table.load()
        except:
            dynamodb.create_table(
                TableName=f"{DYNAMODB_TABLE_PREFIX}_medical_records",
                KeySchema=[
                    {'AttributeName': 'patientId', 'KeyType': 'HASH'},
                    {'AttributeName': 'recordId', 'KeyType': 'RANGE'}
                ],
                AttributeDefinitions=[
                    {'AttributeName': 'patientId', 'AttributeType': 'S'},
                    {'AttributeName': 'recordId', 'AttributeType': 'S'}
                ],
                BillingMode='PAY_PER_REQUEST'
            )
            medical_records_table.wait_until_exists()
            print(f"[OK] Created {DYNAMODB_TABLE_PREFIX}_medical_records table")

        # Notifications table
        try:
            notifications_table.load()
        except:
            dynamodb.create_table(
                TableName=f"{DYNAMODB_TABLE_PREFIX}_notifications",
                KeySchema=[
                    {'AttributeName': 'userId', 'KeyType': 'HASH'},
                    {'AttributeName': 'notificationId', 'KeyType': 'RANGE'}
                ],
                AttributeDefinitions=[
                    {'AttributeName': 'userId', 'AttributeType': 'S'},
                    {'AttributeName': 'notificationId', 'AttributeType': 'S'}
                ],
                BillingMode='PAY_PER_REQUEST'
            )
            notifications_table.wait_until_exists()
            print(f"[OK] Created {DYNAMODB_TABLE_PREFIX}_notifications table")

        # Reviews table
        try:
            reviews_table.load()
        except:
            dynamodb.create_table(
                TableName=f"{DYNAMODB_TABLE_PREFIX}_reviews",
                KeySchema=[
                    {'AttributeName': 'doctorId', 'KeyType': 'HASH'},
                    {'AttributeName': 'reviewId', 'KeyType': 'RANGE'}
                ],
                AttributeDefinitions=[
                    {'AttributeName': 'doctorId', 'AttributeType': 'S'},
                    {'AttributeName': 'reviewId', 'AttributeType': 'S'}
                ],
                BillingMode='PAY_PER_REQUEST'
            )
            reviews_table.wait_until_exists()
            print(f"[OK] Created {DYNAMODB_TABLE_PREFIX}_reviews table")

        print("[OK] All DynamoDB tables initialized successfully")
    except Exception as e:
        print(f"[WARNING] Error initializing DynamoDB tables: {e}")

