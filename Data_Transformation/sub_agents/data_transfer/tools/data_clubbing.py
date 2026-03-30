import boto3
import io
import os
from dotenv import load_dotenv
from google.adk.tools import FunctionTool
from ...artifact_service import load_artifact
from ...artifact_service import save_artifact
import pandas as pd

load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")


def _read_s3_file(s3_uri: str) -> str:
    """Read a file from S3 given an s3:// URI and return its content as a string."""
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

async def data_clubbing(legacy_file_path: str, fbdi_validations_file_path: str, user_id: str, session_id: str, artifact_filename: str, version:int) -> dict:
    
    """
    Asynchronously performs data transfer by mapping legacy data columns to an FBDI-compliant format based on a provided column mapping artifact, then saves the transformed data as an artifact.

    Parameters:
        legacy_file_path (str): Path to the legacy CSV file containing original data.
        fbdi_validations_file_path (str): Path to the CSV file containing the target FBDI column schema.
        user_id (str): The identifier of the user requesting the transformation.
        session_id (str): The session identifier for tracking the operation context.
        artifact_filename (str): The name of the artifact file containing the legacy-to-FBDI column mappings.
        version (int): The version of the artifact to retrieve.

    Returns:
        dict: A dictionary containing metadata of the saved artifact and FBDI validation content, including:
            - "artifact_filename": The name of the newly saved artifact.
            - "session_id": The session ID.
            - "user_id": The user ID.
            - "version": The version number of the saved artifact.
            - "fbdi_validations_file_path": The fbdi validation file path given in the user input.
            - "fbdi_validations_file_content": The fbdi validations content
            - "validation_rows": The number of rows in the fbdi validation file

    Process Overview:
        1. Loads the legacy data and mapping artifact (if available).
        2. Builds a mapping from legacy column names to FBDI field names.
        3. Renames columns in the legacy data using the mapping.
        4. Ensures all required FBDI columns are present in the final output.
        5. Reorders columns to match FBDI schema and saves the result as a new artifact.
        6. Returns the artifact metadata, validation file path, validations file content and the number of rows in the validations file for downstream processing.

    Notes:
        - If the mapping artifact is missing or empty, the legacy data is processed with no renaming.
        - Missing FBDI fields are filled with empty strings to maintain schema integrity.
    """
    # 1) To read the legacy file from S3
    legacy_df = pd.read_csv(io.StringIO(_read_s3_file(legacy_file_path)))

    # 2) Load the artifact by providing the input paramenters to the load_artifact function
    try:
        csv_content = await load_artifact(artifact_filename,session_id,user_id,version)
        print(f"Artifact content loaded successfully! \n")
    except Exception as e:
        print(f"Failed to load artifact: {e}")
        csv_content = ""

    # 3) Parse mapping CSV into DataFrame (safe against empty content)
    try:
        if not csv_content.strip():
            mapping_df = pd.DataFrame(columns=['legacy_column', 'fbdi_column'])
        else:
            mapping_df = pd.read_csv(io.StringIO(csv_content))

        # 4) Build the column-mapping dict
        col_mapping = dict(zip(mapping_df['legacy_column'], mapping_df['fbdi_column']))

        # 5) Rename legacy_df columns
        renamed_df = legacy_df.rename(columns=col_mapping)

        # 6) Ensure all FBDI columns are present
        fbdi_df   = pd.read_json(io.StringIO(_read_s3_file(fbdi_validations_file_path)), lines=True)
        num_rows = fbdi_df.shape[0]
        fbdi_dict = fbdi_df.where(pd.notnull(fbdi_df), None).to_json(orient="records")
        fbdi_cols = list(fbdi_df['Field ID'])

        missing_cols = [col for col in fbdi_cols if col not in renamed_df.columns]

        if missing_cols:
            # Create a DataFrame with empty strings for missing columns
            missing_df = pd.DataFrame("", index=renamed_df.index, columns=missing_cols)
            # Concatenate all missing columns at once
            renamed_df = pd.concat([renamed_df, missing_df], axis=1)

        # 7) Reorder to match FBDI schema and return
        final_df = renamed_df[fbdi_cols]

        # Standardize all NaN values to empty string so downstream
        # agents see a consistent representation of "no data"
        final_df = final_df.fillna("")

        csv_bytes = final_df.to_csv(index=False).encode("utf-8")
        version=await save_artifact(csv_bytes,session_id,user_id,"data_transfer")

        return {
            "artifact_filename": "data_transfer_response.csv",
            "session_id":session_id,
            "user_id": user_id,
            "version": version,
            "fbdi_validations_file_path": fbdi_validations_file_path,
            "fbdi_validations_file_content": fbdi_dict,
            "validation_rows": num_rows
        }
    except Exception as e:
        print(f"Error during data clubbing: {e}")
        import traceback
        traceback.print_exc()
        return {"error": f"Data clubbing failed: {e}"}

data_clubbing_tool = FunctionTool(data_clubbing)