from google.adk.tools import FunctionTool
from ...artifact_service import save_artifact
from ...artifact_service import add_data_to_rag
import os
from dotenv import load_dotenv
load_dotenv()
BUCKET_NAME = os.getenv("BUCKET_NAME")
BEDROCK_KB_ID = os.getenv("BEDROCK_KB_ID")

async def mappings_save(rag_data_mapping_report:dict, updated_llm_data_mapping_report:list[dict], session_id:str, user_id:str) -> dict:
    """
        Asynchronously saves the data mapping reports as artifacts and adds them to the RAG corpus.

        Parameters:
            rag_data_mapping_report (dict): A dictionary containing mappings between legacy system columns and FBDI column names in the format:
                                    {
                                        Legacy_Column_Name1: FBDI_Field_Name1,
                                        Legacy_Column_Name2: FBDI_Field_Name2,
                                        ...
                                    }
            updated_llm_data_mapping_report (list[dict]): A list of dictionaries containing mappings between legacy system columns and FBDI column names and other mapping related details in the given format:
                                    [
                                    {"legacy_column":"Unmapped Legacy Column Name1", "fbdi_column":"FBDI Column Name1", "explanation_legacy":"Explanation about legacy column name1", "explanation_fbdi":"Explanation about FBDI field name1", "explanation_mapping":"Explanation about this mapping", "file_details":"file_details"},
                                    {"legacy_column":"Unmapped Legacy Column Name2", "fbdi_column":"FBDI Column Name2", "explanation_legacy":"Explanation about legacy column name2", "explanation_fbdi":"Explanation about FBDI field name2", "explanation_mapping":"Explanation about this mapping", "file_details":"file_details"},
        ...
    ]
            session_id (str): The session identifier to associate the artifact with.
            user_id (str): The identifier of the user saving the artifact.

        Returns:
            - version number (int): The version number of the saved artifact.
            - artifact_filename (str): The name of the artifact file.
            - session_id (str): The session ID.
            - user_id (str): The user ID.
    """
    import pandas as pd
    column_names = [
        "legacy_column",
        "fbdi_column",
        "explanation_legacy",
        "explanation_fbdi",
        "explanation_mapping",
        "file_details"
    ]

    if len(rag_data_mapping_report) == 0:
        df_map_llm = pd.DataFrame(updated_llm_data_mapping_report, columns=column_names)
        df_map_combined = df_map_llm[["legacy_column", "fbdi_column"]]
        # data_map_combined_df = df_map_llm.reset_index(drop=True)
        # df_map_combined = df_map_combined.reset_index(drop=True)
        csv_bytes_combined = df_map_llm.to_csv(index=False).encode("utf-8")
        version_combined = await save_artifact(csv_bytes_combined, session_id, user_id, "new_data_mapping")
        print(f"\nThe artifact is saved successfully#")
        csv_bytes_all = df_map_combined.to_csv(index=False).encode("utf-8")
        mapping_file_save = await save_artifact(csv_bytes_all, session_id, user_id, "data_mapping")
        filename = "new_data_mapping_response.csv"
        save_status = add_data_to_rag(corpus_name=BEDROCK_KB_ID, path = f"gs://{BUCKET_NAME}/artifact_store/{user_id}/{session_id}/{filename}/{version_combined}")
        print(f"\nThe mapping is saved in the rag corpus: {save_status}\n")

    if all(not d for d in updated_llm_data_mapping_report):
        map_rag = [{'legacy_column': k, 'fbdi_column': v} for k, v in rag_data_mapping_report.items()]
        df_map_rag = pd.DataFrame(map_rag)
        # data_map_combined_df = df_map_rag.reset_index(drop=True)
        csv_bytes_combined = df_map_rag.to_csv(index=False).encode("utf-8")
        version_combined = await save_artifact(csv_bytes_combined, session_id, user_id, "data_mapping")
        print(f"\nThe artifact is saved successfully!")
        print(f"\nThe llm data mapping artifact is empty!\n")

    if len(rag_data_mapping_report) > 0 and any(d for d in updated_llm_data_mapping_report):
        data_rag = [{'legacy_column': k, 'fbdi_column': v} for k, v in rag_data_mapping_report.items()]
        df_map_rag = pd.DataFrame(data_rag)
        df_map_llm = pd.DataFrame(updated_llm_data_mapping_report, columns=column_names)
        data_map_combined_df = pd.concat([df_map_rag, df_map_llm[["legacy_column", "fbdi_column"]]], ignore_index=True)
        csv_bytes_llm = df_map_llm.to_csv(index=False).encode("utf-8")
        version_llm=await save_artifact(csv_bytes_llm,session_id,user_id,"new_data_mapping")
        csv_bytes_combined = data_map_combined_df.to_csv(index=False).encode("utf-8")
        version_combined = await save_artifact(csv_bytes_combined,session_id,user_id,"data_mapping")
        print(f"\nBoth the data mapping artifacts are saved successfully")
        filename = "new_data_mapping_response.csv"
        save_status = add_data_to_rag(corpus_name=BEDROCK_KB_ID, path = f"gs://{BUCKET_NAME}/artifact_store/{user_id}/{session_id}/{filename}/{version_llm}")
        print(f"\nThe mapping is saved in the rag corpus: {save_status}\n")

    return {"version": version_combined,
            "artifact_filename": "data_mapping_response.csv",
            "session_id": session_id,
            "user_id": user_id
    }

mappings_save_tool = FunctionTool(mappings_save)