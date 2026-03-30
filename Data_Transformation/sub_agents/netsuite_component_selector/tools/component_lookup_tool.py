import boto3
import os
import json
import logging
from dotenv import load_dotenv
from google.adk.tools import FunctionTool
from typing import List, Dict, Any, Optional
from collections import defaultdict

load_dotenv()

logger = logging.getLogger(__name__)

S3_BUCKET = os.getenv("COMPONENT_LOOKUP_S3_BUCKET", "aeccar")
S3_KEY = os.getenv("COMPONENT_LOOKUP_S3_KEY", "internal_id_table.json")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

_COMPONENT_CACHE: Optional[List[Dict[str, Any]]] = None
_HEADER_INDEX: Optional[Dict[str, List[Dict[str, Any]]]] = None


def _read_table_from_s3(force_reload: bool = False) -> List[Dict[str, Any]]:
    """
    Read internal_id_table.json from S3 and convert to a list of
    component records: [{record_type, headers, fields}, ...].
    Cached in memory after first load.
    """
    global _COMPONENT_CACHE

    if _COMPONENT_CACHE is not None and not force_reload:
        return _COMPONENT_CACHE

    client = boto3.client(
        "s3",
        region_name=AWS_REGION,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )

    response = client.get_object(Bucket=S3_BUCKET, Key=S3_KEY)
    raw = json.loads(response["Body"].read().decode("utf-8"))

    components: List[Dict[str, Any]] = []
    for record_type, fields in raw.items():
        components.append({
            "record_type": record_type,
            "headers": list(fields.keys()),
            "fields": fields,
        })

    _COMPONENT_CACHE = components
    logger.info("Loaded %d component types from s3://%s/%s", len(components), S3_BUCKET, S3_KEY)
    return components


def _build_header_index(components: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """Pre-index headers for O(1) lookup."""
    index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for comp in components:
        for h in comp["headers"]:
            index[h.upper()].append(comp)

    return index


def component_lookup(
    headers: List[str],
    dtype_grid: Optional[List[List[str]]] = None,
    force_reload: bool = False,
) -> Dict[str, Any]:
    """
    Fast lookup using header indexing.
    Returns only candidate components that match
    at least one header, reducing payload and latency.
    """
    global _HEADER_INDEX

    print(f"\n[COMPONENT_LOOKUP] Called with {len(headers)} headers: {headers[:5]}{'...' if len(headers) > 5 else ''}")

    try:
        components = _read_table_from_s3(force_reload=force_reload)
        print(f"[COMPONENT_LOOKUP] Loaded {len(components)} component types from S3")

        if _HEADER_INDEX is None or force_reload:
            _HEADER_INDEX = _build_header_index(components)

        candidates = []
        seen_types = set()

        for hdr in headers:
            matches = _HEADER_INDEX.get(hdr.upper(), [])
            for m in matches:
                rt = m["record_type"]
                if rt not in seen_types:
                    candidates.append(m)
                    seen_types.add(rt)

        print(f"[COMPONENT_LOOKUP] Found {len(candidates)} candidate components: {[c['record_type'] for c in candidates]}")

        return {
            "input_headers": headers,
            "input_dtype_grid": dtype_grid if dtype_grid else [],
            "candidate_components": candidates,
        }

    except Exception as e:
        logger.error(f"Component lookup failed: {e}")
        return {"error": f"Component lookup failed: {str(e)}"}


component_lookup_tool = FunctionTool(component_lookup)
