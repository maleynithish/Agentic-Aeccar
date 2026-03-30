from google.adk.agents import SequentialAgent
from .sub_agents.data_mapping import data_mapping_agent
from .sub_agents.data_transfer import data_transfer_agent
from .sub_agents.data_validation import data_validation_agent
from .sub_agents.data_transform import data_transform_agent


root_agent = SequentialAgent(
    name="data_transformation_agent",
    sub_agents=[
        data_mapping_agent,
        data_transfer_agent,
        data_validation_agent,
        data_transform_agent,
    ]
)