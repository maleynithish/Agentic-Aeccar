from google.adk.agents import Agent
from google.adk.models.lite_llm import LiteLlm
from .tools.bedrock_code_interpreter import bedrock_code_interpreter_tool
from .tools.extract_validation_data import extract_validation_data_tool
from .tools.combine_validation_issues_file import combine_validation_issues_tool
from ..prompts import data_validation_prompt

data_validation_agent = Agent(
    name="DataValidationAgent",
    model=LiteLlm(model="bedrock/us.anthropic.claude-4-sonnet-20260219-v1:0"),
    instruction = data_validation_prompt,
    description = "You are a Data Validation Agent responsible for validating a data file against predefined validation rules (from extract_validation_data_tool) using a bedrock_code_interpreter_tool and saving the issues files created at the bedrock_code_interpreter_tool as a combine file using combine_validation_issues_tool",
    tools=[extract_validation_data_tool, bedrock_code_interpreter_tool, combine_validation_issues_tool],
    output_key="data_issues"
)