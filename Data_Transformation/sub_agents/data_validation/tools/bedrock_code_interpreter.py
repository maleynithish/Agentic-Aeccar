import os
import boto3
from ...artifact_service import load_artifact
from ...artifact_service import save_artifact
from google.adk.tools import FunctionTool
from dotenv import load_dotenv
load_dotenv()
import sys
import traceback
BEDROCK_SESSION_TIMEOUT = int(os.getenv("BEDROCK_SESSION_TIMEOUT", "200"))

# Initialize Amazon Bedrock AgentCore code interpreter client
REGION = os.getenv('AWS_REGION')
CODE_INTERPRETER_ID = os.getenv('BEDROCK_CODE_INTERPRETER_ID')

# Initialize Bedrock AgentCore client
code_client = boto3.client(
    service_name="bedrock-agentcore",
    region_name="us-east-1",
    endpoint_url=f"https://bedrock-agentcore.{REGION}.amazonaws.com"
)

def start_session():
    response = code_client.start_code_interpreter_session(
        codeInterpreterIdentifier=CODE_INTERPRETER_ID,
        name='adk-integration-session',
        sessionTimeoutSeconds=BEDROCK_SESSION_TIMEOUT
    )
    return response['sessionId']

def stop_session(session_id):
    return code_client.stop_code_interpreter_session(
        codeInterpreterIdentifier=CODE_INTERPRETER_ID,
        sessionId=session_id
    )

def invoke_code(session_id, code_text):
    arguments = {
        'language': 'python',
        'code': code_text
    }
    response = code_client.invoke_code_interpreter(
        codeInterpreterIdentifier=CODE_INTERPRETER_ID,
        sessionId=session_id,
        name='executeCode',
        arguments=arguments
    )

    output = []
    for event in response.get('stream', []):
        if 'result' in event:
            result = event['result']
            if 'content' in result:
                for content_item in result['content']:
                    if content_item.get('type') == 'text':
                        output.append(content_item['text'])
    return '\n'.join(output)

async def bedrock_code_interpreter(artifact_filename:str, session_id:str, user_id:str, version:int, code_text: str) -> dict:
    import pandas as pd
    import ast
    try:
        file_content =  await load_artifact(artifact_filename,session_id,user_id,version)
        print(f"\nCode generated: {code_text}")
        # print(f"file_content: {file_content}")

        session_id_bedrock = start_session()
        print(f"\nStarted Bedrock session with ID for data validation: {session_id_bedrock}")

        code_client.invoke_code_interpreter(
        codeInterpreterIdentifier=CODE_INTERPRETER_ID,
        sessionId=session_id_bedrock,
        name="writeFiles",
        arguments={
        "content": [{"path": artifact_filename, "text": file_content}]
        }
        )

        result = invoke_code(session_id_bedrock, code_text)

        stop_session(session_id_bedrock)
        
        error_dict = ast.literal_eval(result)
        # print(f"Error dictionary: {error_dict}")
        unique_issues = set()
        for issue_dict in error_dict.values():
            for key, value in issue_dict.items():
                unique_issues.add((key, value))

        unique_issue_dicts = [{key: value} for key, value in unique_issues]

        print(f"\nUnique_issues: {unique_issue_dicts}\n")

        if unique_issue_dicts:
            data_valid_agent_df = pd.DataFrame.from_dict(error_dict, orient='index')
            csv_bytes = data_valid_agent_df.to_csv(index=False).encode("utf-8")
            version3=await save_artifact(csv_bytes,session_id,user_id,"data_validation")
            versions = []
            versions.append(version3)
            print(f"\nThe data validation artifact is saved successfully, version: {version3}\n")
            
            return {
                'artifact_filename': "data_validation_response.csv",
                'session_id': session_id,
                'user_id': user_id,
                'version': versions,
                'issues': unique_issue_dicts
            }
        else:
            print("\n✅ No validation issues found in this group.\n")
            return {
                'artifact_filename': "data_validation_response.csv",
                'session_id': session_id,
                'user_id': user_id,
                'version': [],
                'issues': []
            }

    except Exception as e:
        exc_type, exc_value, exc_traceback = sys.exc_info()
        lineno = exc_traceback.tb_lineno
        traceback.print_exc()
        return {'error': f"{e} on line {lineno} with the traceback error {traceback.format_exc()}"}
        

# Register as ADK FunctionTool
bedrock_code_interpreter_tool = FunctionTool(bedrock_code_interpreter)
