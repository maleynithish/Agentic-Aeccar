from google.adk.agents import Agent
from google.adk.models.lite_llm import LiteLlm
from .tools.bedrock_code_interpreter import bedrock_code_interpreter_tool
from .tools.extract_validations_issues import extract_validations_and_issues_tool
from ..prompts import data_transformation_prompt


data_transform_agent = Agent(
    name="DataTransformAgent",
    model=LiteLlm(model="bedrock/us.anthropic.claude-4-sonnet-20260219-v1:0"),
    instruction = data_transformation_prompt,
    description = "You are a Data Transformation Agent responsible for transforming/correcting the data file with the help of issues file, using predefined rules. You can extract the validations data and complete issues data using extract_validations_and_issues_tool and then correct the data using bedrock_code_interpreter_tool",
    tools=[extract_validations_and_issues_tool, bedrock_code_interpreter_tool],
    output_key="corrected_data",
)