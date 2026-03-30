from google.adk.tools import FunctionTool
from ...artifact_service import load_artifact
from ...artifact_service import save_artifact
import pandas as pd
import io

async def combine_validation_issues(unique_issues_dict:dict, artifact_filename:str, user_id:str, session_id:str, versions:list) -> dict:
    """
    Combines the seggregated validation issue files into a single artifact
    """

    combined_df = pd.DataFrame()
    for version in versions:
        content = await load_artifact(artifact_filename,session_id,user_id,version)
        if content:
            print(f"\nContent_from_artifacts: {content}")
            df = pd.read_csv(io.StringIO(content))
            combined_df = pd.concat([combined_df, df], ignore_index=True)

    if combined_df.empty:
        return {
            'issues': "No issues found"
        }

    csv_bytes = combined_df.to_csv(index=False).encode("utf-8")
    invoking_agent = "data_validation_final"

    final_version = await save_artifact(csv_bytes,session_id,user_id,invoking_agent)
    return {
        'artifact_filename': "data_validation_final_response.csv",
        'session_id': session_id,
        'user_id': user_id,
        'version': final_version,
        'issues': unique_issues_dict
    }

combine_validation_issues_tool = FunctionTool(combine_validation_issues)