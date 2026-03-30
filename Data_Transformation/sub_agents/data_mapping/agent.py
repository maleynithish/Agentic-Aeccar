from google.adk.agents import Agent
from google.adk.models.lite_llm import LiteLlm
from .tools.file_resolver import file_resolver_tool
from .tools.rag_query import rag_query_tool
from .tools.mapping_review import mapping_review_tool
from .tools.mapping_save import mappings_save_tool
from ..prompts import data_mapping_prompt

data_mapping_agent = Agent(
    name="data_mapping_agent",
    model="gemini-2.5-pro",
    instruction=data_mapping_prompt,
    description="You are a Data Mapping Agent, responsible for mapping column names between a legacy system CSV file and a FBDI validations file using rag query tool and your llm reasoning",
    tools=[file_resolver_tool, rag_query_tool, mapping_review_tool, mappings_save_tool],
    output_key="data_mapping_response"
)