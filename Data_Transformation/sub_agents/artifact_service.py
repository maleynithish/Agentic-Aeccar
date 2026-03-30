import boto3
import json
import os
import time
from dotenv import load_dotenv

load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
BEDROCK_KB_ID = os.getenv("BEDROCK_KB_ID")
BUCKET_NAME = os.getenv("BUCKET_NAME")
DEFAULT_CHUNK_SIZE = int(os.getenv("DEFAULT_CHUNK_SIZE", "1000"))
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "5"))

# --- GCS Artifact Service (unchanged) ---

from google.adk.artifacts import GcsArtifactService
from google.genai.types import Part, Blob
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")


async def save_artifact(
    csv_bytes: bytes,
    session_id: str,
    user_id: str,
    invoking_agent: str,
) -> int:
    artifact_service = GcsArtifactService(
        project=GOOGLE_CLOUD_PROJECT,
        bucket_name=BUCKET_NAME
    )
    part = Part(inline_data=Blob(mime_type="text/csv", data=csv_bytes))
    filename = f"{invoking_agent}_response.csv"
    version = await artifact_service.save_artifact(
        app_name="artifact_store",
        user_id=user_id,
        session_id=session_id,
        filename=filename,
        artifact=part
    )
    return version


async def load_artifact(
    filename: str,
    session_id: str,
    user_id: str,
    version: int,
) -> str:
    artifact_service = GcsArtifactService(
        project=GOOGLE_CLOUD_PROJECT,
        bucket_name=BUCKET_NAME
    )
    # Normalize: ensure filename ends with .csv
    if not filename.endswith(".csv"):
        filename = filename + ".csv"
    print(f"\n[ARTIFACT] Loading '{filename}'... version {version}...")
    loaded = await artifact_service.load_artifact(
        filename=filename,
        app_name="artifact_store",
        user_id=user_id,
        session_id=session_id,
        version=version
    )
    if loaded and loaded.inline_data:
        return loaded.inline_data.data.decode("utf-8")
    else:
        print("⚠️ Artifact is empty or not found.")
        return ""


# --- AWS Bedrock Knowledge Base (replaces Google RAG) ---

def _get_bedrock_agent_client():
    """Create a boto3 Bedrock Agent Runtime client."""
    return boto3.client(
        "bedrock-agent-runtime",
        region_name=AWS_REGION,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )


def _get_bedrock_agent_management_client():
    """Create a boto3 Bedrock Agent management client (for ingestion jobs)."""
    return boto3.client(
        "bedrock-agent",
        region_name=AWS_REGION,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )


def add_data_to_rag(
    corpus_name: str,
    path: str,
) -> dict:
    """
    Upload a file from GCS path to S3 and trigger a Bedrock KB ingestion job.

    Args:
        corpus_name (str): Not used (kept for backward-compatible signature).
                           The KB ID is read from BEDROCK_KB_ID env variable.
        path (str): GCS path of the file (gs://bucket/...) — used to derive the S3 key.

    Returns:
        dict: Status of the ingestion job.
    """
    kb_id = BEDROCK_KB_ID
    if not kb_id:
        return {"status": "error", "message": "BEDROCK_KB_ID not set in environment."}

    try:
        # Derive S3 key from GCS path (reuse same bucket name in S3)
        # Path form: gs://gcs_artifacts/artifact_store/session/user/file/version
        s3_key = path.replace(f"gs://{BUCKET_NAME}/", "")

        # Download from GCS and upload to S3
        from google.cloud import storage as gcs
        gcs_client = gcs.Client.from_service_account_json(os.getenv("GOOGLE_APPLICATION_CREDENTIALS"))
        gcs_bucket = gcs_client.bucket(BUCKET_NAME)
        blob = gcs_bucket.blob(s3_key)
        file_bytes = blob.download_as_bytes()

        s3_client = boto3.client(
            "s3",
            region_name=AWS_REGION,
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        )
        s3_bucket = os.getenv("BEDROCK_KB_BUCKET", BUCKET_NAME)
        s3_client.put_object(Bucket=s3_bucket, Key=s3_key, Body=file_bytes)
        print(f"[KB] Uploaded to s3://{s3_bucket}/{s3_key}")

        # Get the data source ID for this KB
        bedrock_mgmt = _get_bedrock_agent_management_client()
        datasources = bedrock_mgmt.list_data_sources(knowledgeBaseId=kb_id)
        data_source_id = datasources["dataSourceSummaries"][0]["dataSourceId"]

        # Start ingestion job
        job = bedrock_mgmt.start_ingestion_job(
            knowledgeBaseId=kb_id,
            dataSourceId=data_source_id,
        )
        ingestion_job_id = job["ingestionJob"]["ingestionJobId"]
        print(f"[KB] Ingestion job started: {ingestion_job_id}")

        # Poll until complete
        for _ in range(30):
            status_resp = bedrock_mgmt.get_ingestion_job(
                knowledgeBaseId=kb_id,
                dataSourceId=data_source_id,
                ingestionJobId=ingestion_job_id,
            )
            status = status_resp["ingestionJob"]["status"]
            if status in ("COMPLETE", "FAILED", "STOPPED"):
                break
            time.sleep(5)

        return {
            "status": "success",
            "message": f"Ingestion job {ingestion_job_id} finished with status: {status}",
            "kb_id": kb_id,
        }

    except Exception as e:
        return {
            "status": "error",
            "message": f"Error adding data to Bedrock KB: {str(e)}",
        }


async def retrieve_info_from_rag(
    corpus_name: str,
    query: str,
) -> dict:
    """
    Retrieve information from the AWS Bedrock Knowledge Base.

    Args:
        corpus_name (str): Not used (kept for backward-compatible signature).
                           The KB ID is read from BEDROCK_KB_ID env variable.
        query (str): Natural language query string.

    Returns:
        dict: Retrieved text results.
    """
    kb_id = BEDROCK_KB_ID
    if not kb_id:
        return {"results": "BEDROCK_KB_ID not set in environment."}

    try:
        client = _get_bedrock_agent_client()
        print(f"Query at KB retrieval: {query}")

        response = client.retrieve(
            knowledgeBaseId=kb_id,
            retrievalQuery={"text": query},
            retrievalConfiguration={
                "vectorSearchConfiguration": {"numberOfResults": RAG_TOP_K}
            },
        )

        content = [r["content"]["text"] for r in response.get("retrievalResults", [])]
        return {"results": content}

    except Exception as e:
        return {"results": f"Error retrieving data from Bedrock KB: {str(e)}"}
