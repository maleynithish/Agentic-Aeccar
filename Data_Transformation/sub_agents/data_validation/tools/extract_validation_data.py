from google.adk.tools import FunctionTool
from ...artifact_service import load_artifact

async def extract_validation(artifact_filename:str, session_id: str, user_id: str, version:int, validation_group:int) -> dict:
    """
    Takes the content in grouped validation file and provide the content for one validation group at a time.
    """
    try:
        import pandas as pd
        import io
        csv_content = await load_artifact(artifact_filename,session_id,user_id,version)
        fbdi_df = pd.read_csv(io.StringIO(csv_content))
        max_groups = int(fbdi_df["validation_group"].max())
        sub_df = fbdi_df[fbdi_df['validation_group'] == validation_group]
        fbdi_dict = sub_df.fillna("").to_dict(orient="records")
        print(f"\nFBDI dictionary: {fbdi_dict}")
        
        return {"data": fbdi_dict, "num_of_validation_groups": max_groups}
    
    except Exception as e:
        return {"error": str(e)}

extract_validation_data_tool = FunctionTool(extract_validation)