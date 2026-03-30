from google.adk.tools import FunctionTool
from ...artifact_service import save_artifact

async def combine_validations(grouped_fbdi_validations_file_content:list[dict], session_id:str, user_id:str) -> dict:
    """
    Takes the grouped_fbdi_validations_file_content and convert it into an artifact.
    """
    print(f"Grouped validations file content: {grouped_fbdi_validations_file_content}")
    import pandas as pd
    df_new_validations = pd.DataFrame(grouped_fbdi_validations_file_content)
    csv_bytes_new_validations = df_new_validations.to_csv(index=False).encode("utf-8")
    version_new_validations = await save_artifact(csv_bytes_new_validations, session_id, user_id, "grouped_validations_file")
    
    return {"artifact_name": "grouped_validations_file_response",
            "session_id": session_id,
            "user_id": user_id,
            "version": version_new_validations}

combine_validations_tool = FunctionTool(combine_validations)