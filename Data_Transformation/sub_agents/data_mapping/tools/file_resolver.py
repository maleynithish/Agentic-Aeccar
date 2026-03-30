import boto3
import os
from dotenv import load_dotenv
from google.adk.tools import FunctionTool

load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
BEDROCK_KB_ID = os.getenv("BEDROCK_KB_ID")
SOURCE_FILES_PREFIX = "s3://aeccar/source_files/"
VALIDATION_FILES_PREFIX = "s3://aeccar/validation_files/"


def file_resolver(user_query: str, user_id: str, session_id: str) -> dict:
    """
    Resolves a natural language user query to S3 file paths by querying the Bedrock
    Knowledge Base. Uses metadata filtering for source files and prefix filtering
    for validation files.

    Input parameters:
        user_query (str): Natural language request, e.g. "Get me my vendor bills file".
        user_id (str): Identifier of the user initiating the session.
        session_id (str): Identifier of the current session.

    Returns:
        dict: A dictionary containing:
            - "legacy_file_path": S3 URI of the matched source/legacy file.
            - "fbdi_validations_file_path": S3 URI of the matched FBDI validation file.
            - "file_details": The original user query (used as description downstream).
            - "user_id": User ID.
            - "session_id": Session ID.
        Don't display the result on the screen.
    """
    try:
        client = boto3.client(
            "bedrock-agent-runtime",
            region_name=AWS_REGION,
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        )

        # Query 1: Find source file using metadata filter (file_type = "source")
        source_response = client.retrieve(
            knowledgeBaseId=BEDROCK_KB_ID,
            retrievalQuery={"text": user_query},
            retrievalConfiguration={
                "vectorSearchConfiguration": {
                    "numberOfResults": 3,
                    "filter": {
                        "equals": {"key": "file_type", "value": "source"}
                    },
                }
            },
        )

        source_results = source_response.get("retrievalResults", [])
        print(f"\nSource query returned {len(source_results)} results:")
        legacy_file_path = None
        for r in source_results:
            uri = r.get("location", {}).get("s3Location", {}).get("uri", "")
            print(f"  - {uri}")
            if uri.startswith(SOURCE_FILES_PREFIX) and legacy_file_path is None:
                legacy_file_path = uri

        if not legacy_file_path:
            return {"error": f"No source file found for query: {user_query}"}

        # Query 2: Find validation file (no metadata filter, use prefix filtering)
        val_response = client.retrieve(
            knowledgeBaseId=BEDROCK_KB_ID,
            retrievalQuery={"text": user_query},
            retrievalConfiguration={
                "vectorSearchConfiguration": {"numberOfResults": 10}
            },
        )

        val_results = val_response.get("retrievalResults", [])
        fbdi_validations_file_path = None
        for r in val_results:
            uri = r.get("location", {}).get("s3Location", {}).get("uri", "")
            if uri.startswith(VALIDATION_FILES_PREFIX) and fbdi_validations_file_path is None:
                fbdi_validations_file_path = uri
                break

        if not fbdi_validations_file_path:
            return {"error": f"No validation file found under {VALIDATION_FILES_PREFIX} for query: {user_query}"}

        print(f"\nResolved legacy_file_path: {legacy_file_path}")
        print(f"Resolved fbdi_validations_file_path: {fbdi_validations_file_path}\n")

        return {
            "legacy_file_path": legacy_file_path,
            "fbdi_validations_file_path": fbdi_validations_file_path,
            "file_details": user_query,
            "user_id": user_id,
            "session_id": session_id,
        }

    except Exception as e:
        return {"error": f"Error resolving files from KB: {str(e)}"}


file_resolver_tool = FunctionTool(file_resolver)
