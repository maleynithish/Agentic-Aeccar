# Importing required libraries
from vertexai import agent_engines
from vertexai.preview import reasoning_engines
from Data_Transformation.agent import root_agent
import vertexai
import os
from dotenv import load_dotenv
load_dotenv()
GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
GOOGLE_CLOUD_LOCATION = os.getenv("GOOGLE_CLOUD_LOCATION")
GOOGLE_CLOUD_STAGING_BUCKET = os.getenv("GOOGLE_CLOUD_STAGING_BUCKET")

# Initializing project details
PROJECT_ID = GOOGLE_CLOUD_PROJECT
LOCATION = GOOGLE_CLOUD_LOCATION
STAGING_BUCKET = GOOGLE_CLOUD_STAGING_BUCKET

# Initializing VertexAi
vertexai.init(
    project=PROJECT_ID,
    location=LOCATION,
    staging_bucket=STAGING_BUCKET,)

# Creating the application with root agent
app = reasoning_engines.AdkApp(
        agent=root_agent,
        enable_tracing=True,
    )

# Keeping the applicaiton inside VertexAi's Agent engine
remote_agent = agent_engines.create(
    agent_engine=app,
    requirements=["google-cloud-aiplatform[agent_engines,adk]==1.112.0","pandas", "bedrock-agentcore", "pydantic==2.11.9", "cloudpickle==3.1.1"],
    extra_packages=["./Data_Transformation"],
)

print("Remote Agent resource name:", remote_agent.resource_name)