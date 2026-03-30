from google.adk.agents import Agent
from ..prompts import component_selection_prompt
from .tools.file_sampler_tool import file_sampler_tool
from .tools.component_query import component_query_tool

netsuite_component_selector_agent = Agent(
    name="netsuite_component_selector_agent",
    model="gemini-2.0-flash-001",
    instruction=component_selection_prompt,
    description="You are a Netsuite Component Selector, read the prompt and act accordingly",
    tools=[file_sampler_tool, component_query_tool],
    output_key="component_selection",
)
