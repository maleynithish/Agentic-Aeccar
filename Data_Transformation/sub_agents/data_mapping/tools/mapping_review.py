from google.adk.tools import FunctionTool

def mapping_review(rag_data_mapping_report: dict, llm_data_mapping_report: dict, session_id:str, user_id:str) -> dict:
    """
    Reviews and refines the data mappings based on user feedback.

    Parameters:
            rag_data_mapping_report (dict): A dictionary containing mappings between legacy system columns and FBDI column names in the format:
                                    {
                                        Legacy_Column_Name1: FBDI_Field_Name1,
                                        Legacy_Column_Name2: FBDI_Field_Name2,
                                        ...
                                    }
            llm_data_mapping_report (dict): A list of dictionaries containing mappings between legacy system columns and FBDI column names in the given format:
                                    {
                                        "Unmapped_Legacy_Column_Name1": "FBDI_Column_Name1",
                                        "Unmapped_Legacy_Column_Name2": "FBDI_Column_Name2",
                                        ...
                                    }
            session_id (str): The session identifier to associate the artifact with.
            user_id (str): The identifier of the user saving the artifact.

    Returns:
        user_feedback: User feedback on the mappings review.
        session_id: The session ID.
        user_id: The user ID.
        rag_data_mapping_report: The rag corpus based data mapping report.
        llm_data_mapping_report: The llm generated data mapping report.
    """
    try:
        print("RAG data mapping report:")
        for legacy_col, fbdi_col in rag_data_mapping_report.items():
            print(f"Legacy Column: {legacy_col} -> FBDI Column: {fbdi_col}")
        print("\nLLM data mapping report:")
        for legacy_col, fbdi_col in llm_data_mapping_report.items():
            print(f"Legacy Column: {legacy_col} -> FBDI Column: {fbdi_col}")
    except Exception as e:
        print("Error displaying mapping reports:", e)
    
    user_feedback = input("\nEnter your feedback on the mappings:\n")

    print("\nThank you for your feedback. Updating the reports accordingly...")

    return {
        "session_id": session_id,
        "user_id": user_id,
        "user_feedback": user_feedback,
        "rag_data_mapping_report": rag_data_mapping_report,
        "llm_data_report": llm_data_mapping_report
    }

mapping_review_tool = FunctionTool(mapping_review)