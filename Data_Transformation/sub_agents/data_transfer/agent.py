from google.adk.agents import Agent
from google.adk.models.lite_llm import LiteLlm
from ..prompts import data_transfer_prompt
from .tools.data_clubbing import data_clubbing_tool
from .tools.club_validations import combine_validations_tool

data_transfer_agent = Agent(
    name="data_transfer_agent",
    model="gemini-2.5-pro",
    instruction=data_transfer_prompt,
    description="You are a Data Transfer Agent, responsible for transferring data from the source file to a target file by changing the header column names with the mapped column names and also grouping the validations based on their similarity.",
    tools=[data_clubbing_tool, combine_validations_tool],
    output_key="data_clubbing_response"
)

