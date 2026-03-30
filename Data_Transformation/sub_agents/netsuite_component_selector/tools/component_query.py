import boto3
import json
import os
import logging
from typing import Optional
from dotenv import load_dotenv
from google.adk.tools import FunctionTool

load_dotenv()

logger = logging.getLogger(__name__)

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
BEDROCK_KB_ID = os.getenv("BEDROCK_KB_ID")
RAG_TOP_K = int(os.getenv("RAG_TOP_K", "10"))


def _get_bedrock_agent_client():
    return boto3.client(
        "bedrock-agent-runtime",
        region_name=AWS_REGION,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )


def _build_component_query(headers: list[str], header_types: Optional[dict[str, str]] = None) -> str:
    """
    Build a KB query string from headers and optional type mapping.
    Mirrors the style of rag_query: a clear, structured question for semantic search.
    """
    if not header_types:
        col_spec = ", ".join(h.strip() for h in headers if h and h.strip())
    else:
        parts = []
        for h in headers:
            h = h.strip()
            if not h:
                continue
            t = header_types.get(h, "string")
            parts.append(f"{h} ({t})")
        col_spec = ", ".join(parts)
    return f"Identify the NetSuite record type that best matches a file with these columns and data types: {col_spec}"


def component_query(headers: str, header_types: str = ""):
    """
    Query the AWS Bedrock Knowledge Base for NetSuite component context.

    Args:
        headers: Comma-separated list of column names from the source file.
        header_types: Optional JSON object mapping header names to inferred types, e.g.
            {"Transaction Date": "date", "Amount": "float", "Vendor": "string"}.
            Use the header_types from the file_sampler_tool response.

    Returns dict with 'rag_content': list of {text, score, source_uri}.
    """
    header_list = [h.strip() for h in headers.split(",") if h and h.strip()]
    if not header_list:
        logger.warning("component_query called with empty headers")
        return {"rag_content": []}

    types_map: Optional[dict[str, str]] = None
    if header_types and header_types.strip():
        try:
            types_map = json.loads(header_types)
        except json.JSONDecodeError:
            logger.warning("component_query: invalid header_types JSON, using headers only")

    query = _build_component_query(header_list, types_map)
    print(f"\n[COMPONENT_QUERY] Query: {query[:200]}{'...' if len(query) > 200 else ''}")

    kb_id = BEDROCK_KB_ID
    if not kb_id:
        logger.error("BEDROCK_KB_ID not set in environment")
        return {"rag_content": [], "error": "BEDROCK_KB_ID not set in environment."}

    try:
        client = _get_bedrock_agent_client()

        response = client.retrieve(
            knowledgeBaseId=kb_id,
            retrievalQuery={"text": query},
            retrievalConfiguration={
                "vectorSearchConfiguration": {"numberOfResults": RAG_TOP_K}
            },
        )

        contents = []
        for r in response.get("retrievalResults", []):
            text = r.get("content", {}).get("text", "")
            if not text.strip():
                continue

            score = r.get("score", None)

            location = r.get("location", {})
            source_uri = location.get("s3Location", {}).get("uri", "")

            contents.append({
                "text": text,
                "score": score,
                "source_uri": source_uri,
            })

        contents.sort(key=lambda x: x["score"] or 0.0, reverse=True)

        logger.info(
            "KB query returned %d results. Top score: %s",
            len(contents),
            contents[0]["score"] if contents else "N/A",
        )
        print(f"[KB] {len(contents)} results returned. Top score: {contents[0]['score'] if contents else 'N/A'}")
        print(f"[KB] Full results: {contents}")

        return {"rag_content": contents}

    except Exception as e:
        logger.error(f"Bedrock KB retrieval failed: {e}")
        return {"rag_content": [], "error": str(e)}


component_query_tool = FunctionTool(component_query)
