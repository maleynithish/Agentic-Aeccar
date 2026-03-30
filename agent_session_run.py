import os
from dotenv import load_dotenv
load_dotenv()
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
GOOGLE_CLOUD_LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION")
APP_NAME = os.getenv("APP_NAME")
USER_ID = os.getenv("USER_ID")
GOOGLE_CLOUD_STAGING_BUCKET = os.getenv("GOOGLE_CLOUD_STAGING_BUCKET")
 
PROJECT_ID = GOOGLE_CLOUD_PROJECT
LOCATION = GOOGLE_CLOUD_LOCATION
APP_NAME = APP_NAME
USER_ID = USER_ID
STAGING_BUCKET = GOOGLE_CLOUD_STAGING_BUCKET

import litellm
litellm.num_retries = 3
litellm.request_timeout = 300
litellm.fallbacks = [
    {"bedrock/us.amazon.nova-pro-v1:0": ["vertex_ai/gemini-2.0-flash"]},
    {"vertex_ai/gemini-2.5-pro": ["vertex_ai/gemini-2.0-flash"]},
]

import vertexai
vertexai.init(
    project=os.getenv("GOOGLE_CLOUD_PROJECT", GOOGLE_CLOUD_PROJECT),
    location=os.getenv("GOOGLE_CLOUD_LOCATION", GOOGLE_CLOUD_LOCATION))

from google.genai import Client
client = Client(vertexai=True, project=PROJECT_ID, location=LOCATION)

import asyncio
import json
from google.adk.sessions import VertexAiSessionService
from google.adk.runners import Runner
from google.genai import types

from Data_Transformation.agent import root_agent  # This is your SequentialAgent with sub-agents
from Data_Transformation.sub_agents.artifact_service import load_artifact


import logging
# logging.basicConfig(level=logging.DEBUG)

class _NoFunctionCallWarning(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if "there are non-text parts in the response" in message:
            return False  # Suppress this warning
        return True

logging.getLogger("google_genai.types").addFilter(_NoFunctionCallWarning())

# ---------------------------
# Session + Runner setup
# ---------------------------
session_service = VertexAiSessionService(project=PROJECT_ID, location=LOCATION)

runner = Runner(
    agent=root_agent,
    app_name=APP_NAME,
    session_service=session_service,
)


# ---------------------------
# Main Loop
# ---------------------------
async def main_session(user_query: str):
    """
    Run the full pipeline. The file_resolver_tool inside data_mapping_agent resolves
    the natural language user_query to the correct source and validation file paths.
    """
    session = await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID
    )
    session_id = session.id
    print(f"\nSession created: {session_id}")

    input_data = {
        "user_query": user_query,
        "app_name": "artifact_store",
        "user_id": USER_ID,
        "session_id": session_id,
    }

    input_content = types.Content(role="user", parts=[types.Part(text=json.dumps(input_data))])

    final_response = None
    async for event in runner.run_async(user_id=USER_ID, session_id=session_id, new_message=input_content):
        if event.is_final_response() and event.content and event.content.parts:
            final_response = event.content.parts[0].text
            print(f"Agent Response: {final_response}")

    # Download the final transformed CSV from GCS
    if final_response:
        try:
            # Parse the final agent response to get artifact details
            # Try direct parse first; if it fails, extract the first JSON object from the text
            try:
                response_data = json.loads(final_response)
            except json.JSONDecodeError:
                import re
                match = re.search(r'\{[^{}]*"Artifact_name"[^{}]*\}', final_response, re.DOTALL)
                if not match:
                    match = re.search(r'\{[^{}]*\}', final_response, re.DOTALL)
                if match:
                    response_data = json.loads(match.group())
                else:
                    raise json.JSONDecodeError("No JSON object found", final_response, 0)
            artifact_name = response_data.get("Artifact_name", "data_transform_response.csv")
            version = response_data.get("Version", 0)

            print(f"\n[DOWNLOAD] Fetching final artifact '{artifact_name}' (version {version}) from GCS...")
            csv_content = await load_artifact(artifact_name, session_id, USER_ID, version)

            if csv_content:
                output_dir = os.path.join(os.path.dirname(__file__), "outputs")
                os.makedirs(output_dir, exist_ok=True)
                output_filename = f"artifact_store_{USER_ID}_{session_id}_{artifact_name}"
                if not output_filename.endswith(".csv"):
                    output_filename += ".csv"
                output_path = os.path.join(output_dir, output_filename)

                with open(output_path, "w") as f:
                    f.write(csv_content)
                print(f"[DOWNLOAD] Saved to: {output_path}")
            else:
                print("[DOWNLOAD] No content returned from artifact.")
        except json.JSONDecodeError:
            print("[DOWNLOAD] Could not parse final response as JSON, skipping download.")
        except Exception as e:
            print(f"[DOWNLOAD] Error downloading artifact: {e}")


if __name__ == "__main__":
    import sys
    query = sys.argv[1] if len(sys.argv) > 1 else input("Enter your request: ")
    asyncio.run(main_session(query))