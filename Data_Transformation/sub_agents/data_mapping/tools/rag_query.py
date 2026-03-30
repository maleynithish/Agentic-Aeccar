import boto3
import io
import os
import pandas as pd
from dotenv import load_dotenv
from google.adk.tools import FunctionTool

load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
BEDROCK_KB_ID = os.getenv("BEDROCK_KB_ID")
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "5"))


def _read_s3_file(s3_uri: str) -> str:
    """Read a file from S3 given an s3:// URI and return its content as a string."""
    # Parse s3://bucket/key
    path = s3_uri.replace("s3://", "")
    bucket = path.split("/", 1)[0]
    key = path.split("/", 1)[1]
    s3 = boto3.client(
        "s3",
        region_name=AWS_REGION,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )
    obj = s3.get_object(Bucket=bucket, Key=key)
    return obj["Body"].read().decode("utf-8")


def rag_query(
    legacy_file_path: str,
    fbdi_validations_file_path: str,
    file_details: str,
    user_id: str,
    session_id: str,
    corpus_name: str,
) -> dict:
    """
    Queries the AWS Bedrock Knowledge Base to fetch relevant FBDI column mappings
    for the given legacy column names.

    Input parameters:
        legacy_file_path (str): Path to the legacy data CSV file (GCS path).
        fbdi_validations_file_path (str): Path to the FBDI validation CSV file containing 'FBDI Field Names'.
        file_details (str): The combination of module name, component name and sub component name.
        user_id (str): Identifier of the user initiating the mapping process.
        session_id (str): Identifier of the current session.
        corpus_name (str): Not used — KB ID is read from BEDROCK_KB_ID env variable.

    Returns:
        dict: A dictionary containing:
            - "legacy_file_path": Path to the input legacy file.
            - "fbdi_validations_file_path": Path to the input FBDI template file.
            - "fbdi_columns": List of FBDI column names.
            - "fbdi_field_details": List of dictionaries with metadata for each FBDI field.
            - "legacy_columns": List of legacy column names.
            - "user_id": User ID. 
            - "session_id": Session ID.
            - "rag_content": List of content retrieved from the KB.
            - "file_details": Details about the file being processed.
        Don't display the result on the screen.
    """
    try:
        # Read files from S3
        legacy_df = pd.read_csv(io.StringIO(_read_s3_file(legacy_file_path)))
        fbdi_template_df = pd.read_json(
            io.StringIO(_read_s3_file(fbdi_validations_file_path)), lines=True
        )

        legacy_cols = list(legacy_df.columns)
        fbdi_cols = list(fbdi_template_df["Field ID"])

        # Build FBDI field metadata for LLM reasoning
        fbdi_field_details = []
        for _, row in fbdi_template_df.iterrows():
            detail = {
                "Field ID": row.get("Field ID", ""),
                "Field Name": row.get("Field Name", ""),
            }
            desc = row.get("Field Description", "")
            if desc:
                detail["Field Description"] = desc
            fbdi_field_details.append(detail)

        legacy_cols_str = ", ".join(legacy_cols)
        query = f"Find the FBDI column names for the following legacy column names: {legacy_cols_str}"
        print(f"\nThe KB query is: {query}\n")

        # Query Bedrock Knowledge Base
        kb_id = BEDROCK_KB_ID
        client = boto3.client(
            "bedrock-agent-runtime",
            region_name=AWS_REGION,
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        )

        response = client.retrieve(
            knowledgeBaseId=kb_id,
            retrievalQuery={"text": query},
            retrievalConfiguration={
                "vectorSearchConfiguration": {"numberOfResults": RAG_TOP_K}
            },
        )

        content = [
            r["content"]["text"]
            for r in response.get("retrievalResults", [])
        ]

        print(f"Retrieved Information from KB: {content}\n")
        print(f"fbdi_cols: {fbdi_cols}\n")
        print(f"legacy_cols: {legacy_cols}\n")

        return {
            "legacy_file_path": legacy_file_path,
            "fbdi_validations_file_path": fbdi_validations_file_path,
            "fbdi_columns": fbdi_cols,
            "fbdi_field_details": fbdi_field_details,
            "legacy_columns": legacy_cols,
            "user_id": user_id,
            "session_id": session_id,
            "rag_content": content,
            "file_details": file_details,
        }

    except Exception as e:
        return {"error": f"Error during KB query: {str(e)}"}


rag_query_tool = FunctionTool(rag_query)