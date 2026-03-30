from google.adk.tools import FunctionTool
from ...artifact_service import save_artifact
import csv
import random
import math
import gzip
from typing import List, Dict, Any, Optional
import os
import io
import tempfile
import re
from collections import Counter

# pandas for dataframe convenience (optional)
import pandas as pd

# GCS client (used only if path starts with gs://)
try:
    from google.cloud import storage
except Exception:
    storage = None  # will raise a clear error if used without the library / creds


def _infer_cell_type(value: object) -> str:
    """
    Infer a tight-but-simple type label for a single cell value.
    Returns one of: empty, int, float, bool, date, string
    """
    if value is None:
        return "empty"
    s = str(value).strip()
    if s == "":
        return "empty"

    # boolean-like
    if re.fullmatch(r"(?i)(true|false|t|f|yes|no|y|n)", s):
        return "bool"

    # int (no decimal point, optional sign)
    if re.fullmatch(r"[+-]?\d+", s):
        return "int"

    # float (decimal or scientific)
    if re.fullmatch(r"[+-]?(?:\d+\.\d*|\d*\.\d+)(?:[eE][+-]?\d+)?", s) or re.fullmatch(r"[+-]?\d+[eE][+-]?\d+", s):
        return "float"

    # date-like: try pandas to_datetime (fast path)
    try:
        ts = pd.to_datetime(s, errors="coerce", dayfirst=False, yearfirst=False)
        if not pd.isna(ts):
            return "date"
    except Exception:
        pass

    # fallback
    return "string"


async def sample_file(
    legacy_file_path: str,
    fbdi_validations_file_path: str,
    file_details: str,
    user_id: str,
    session_id: str,
    corpus_name: str,
) -> dict:
    """
    Samples a legacy CSV/TSV file (local or gs://), performs uniform sampling,
    but exposes to the LLM only a table of inferred cell-level types:

      returned dict includes:
        - headers: List[str]
        - dtype_rows: List[List[str]]  <-- each inner list aligns with headers
        - header_types: Dict[str, str]  <-- header -> dominant inferred type (date, int, float, string, bool)
        - total_rows, sample_size, sample_failed, error, file metadata

    The artifact saved is the CSV with first row = headers, next rows = dtype rows.
    """
    print(f"sample_file called with legacy_file_path={legacy_file_path}, file_details={file_details}")

    ret: Dict[str, Any] = {
        "file_details": file_details,
        "corpus_name": corpus_name,
        "file_name": os.path.basename(legacy_file_path) if legacy_file_path else None,
        "user_id": user_id,
        "session_id": session_id,
        "total_rows": 0,
        "sample_size": 0,
        "headers": [],
        "dtype_rows": [],          # list of dtype rows (each row is list of dtype strings)
        "header_types": {},        # header -> dominant type (e.g. {"Transaction Date": "date"})
        "sample_failed": False,
        "error": None,
    }

    def _is_gs(path: str) -> bool:
        return isinstance(path, str) and path.startswith("gs://")

    def _download_gs_to_temp(gs_path: str) -> str:
        if storage is None:
            raise RuntimeError("google.cloud.storage is not available in this environment")
        client = storage.Client()
        _, rest = gs_path.split("gs://", 1)
        bucket_name, _, blob_path = rest.partition("/")
        if not bucket_name or not blob_path:
            raise ValueError(f"invalid gs path: {gs_path}")
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(blob_path)
        if not blob.exists():
            raise FileNotFoundError(f"gs blob not found: {gs_path}")
        tf = tempfile.NamedTemporaryFile(delete=False)
        tf.close()
        blob.download_to_filename(tf.name)
        return tf.name

    def _open_file_local(path: str):
        if path is None:
            raise FileNotFoundError("No file path provided")
        if isinstance(path, bytes):
            return io.TextIOWrapper(io.BytesIO(path), encoding="utf-8", errors="replace")
        if path.endswith(".gz"):
            return gzip.open(path, mode="rt", encoding="utf-8", errors="replace")
        else:
            return open(path, mode="r", encoding="utf-8", errors="replace")

    local_path: Optional[str] = None
    downloaded_temp = False

    try:
        # Resolve local path (download GCS blob if needed)
        if _is_gs(legacy_file_path):
            try:
                local_path = _download_gs_to_temp(legacy_file_path)
                downloaded_temp = True
            except Exception as e:
                ret["sample_failed"] = True
                ret["error"] = f"gcs_download_failed: {str(e)}"
                print(f"GCS download failed: {e}")
                return ret
        else:
            local_path = legacy_file_path

        # ---------- PASS 1: sniff header and count rows ----------
        try:
            with _open_file_local(local_path) as fh:
                sample_for_sniffer = fh.read(64 * 1024)
                fh.seek(0)
                try:
                    sniffer = csv.Sniffer()
                    dialect = sniffer.sniff(sample_for_sniffer, delimiters=[",", "\t", ";", "|"])
                    has_header = sniffer.has_header(sample_for_sniffer)
                except Exception:
                    dialect = csv.get_dialect("excel")
                    has_header = True

                reader = csv.reader(fh, dialect)
                try:
                    first = next(reader)
                except StopIteration:
                    # empty file
                    ret.update({"total_rows": 0, "sample_size": 0, "headers": [], "dtype_rows": [], "header_types": {}})
                    return ret

                if has_header and len(first) > 0 and any(h.strip() for h in first):
                    headers = [h.strip() for h in first]
                    # count remaining rows
                    total = 0
                    for _ in reader:
                        total += 1
                else:
                    # no header: treat 'first' as data row
                    headers = [f"col_{i}" for i in range(len(first))]
                    total = 1  # count the 'first' row
                    for _ in reader:
                        total += 1

                ret["total_rows"] = total
                ret["headers"] = headers
        except Exception as e:
            print(f"Error reading file for counting: {e}")
            ret["sample_failed"] = True
            ret["error"] = f"failed_counting_rows: {str(e)}"
            return ret

        n = ret["total_rows"]

        # ---------- Determine sample size (non-hardcoded heuristic) ----------
        def determine_sample_size(n_rows: int) -> int:
            if n_rows <= 0:
                return 0
            if n_rows <= 100:
                return max(3, int(round(n_rows * 0.30)))
            if n_rows <= 1000:
                return max(30, int(round(n_rows * 0.10)))
            return min(5000, int(round(math.sqrt(n_rows))))

        k = determine_sample_size(n)
        if k >= n:
            k = n
        ret["sample_size"] = k

        # ---------- PASS 2: reservoir sampling of rows (we keep sampled_rows locally only) ----------
        reservoir: List[List[str]] = []
        try:
            with _open_file_local(local_path) as fh:
                # re-sniff
                sample_for_sniffer = fh.read(64 * 1024)
                fh.seek(0)
                try:
                    sniffer = csv.Sniffer()
                    dialect = sniffer.sniff(sample_for_sniffer, delimiters=[",", "\t", ";", "|"])
                    has_header = sniffer.has_header(sample_for_sniffer)
                except Exception:
                    dialect = csv.get_dialect("excel")
                    has_header = True

                reader = csv.reader(fh, dialect)
                # Skip header row if it was detected as header
                if has_header:
                    try:
                        next(reader)
                    except StopIteration:
                        pass

                idx = 0
                if k == 0:
                    sampled_rows = []
                else:
                    for row in reader:
                        # Normalize row length to number of headers (pad/truncate)
                        if len(row) < len(ret["headers"]):
                            row = row + [""] * (len(ret["headers"]) - len(row))
                        elif len(row) > len(ret["headers"]):
                            row = row[: len(ret["headers"])]
                        if idx < k:
                            reservoir.append(row)
                        else:
                            j = random.randint(0, idx)
                            if j < k:
                                reservoir[j] = row
                        idx += 1

                    sampled_rows = [
                        {hdr: (val if val is not None else "") for hdr, val in zip(ret["headers"], r)}
                        for r in reservoir
                    ]

                # Build pandas DataFrame from sampled rows (private)
                if sampled_rows:
                    df = pd.DataFrame(sampled_rows, columns=ret["headers"])
                else:
                    df = pd.DataFrame(columns=ret["headers"])

                # ---------- NEW: build dtype table (one dtype row per sampled row) ----------
                dtype_rows: List[List[str]] = []
                for ridx in range(len(df)):
                    row_types: List[str] = []
                    for hdr in ret["headers"]:
                        val = df.at[ridx, hdr] if hdr in df.columns else None
                        cell_type = _infer_cell_type(val)
                        row_types.append(cell_type)
                    dtype_rows.append(row_types)

                ret["dtype_rows"] = dtype_rows
                
                header_types: Dict[str, str] = {}
                for col_idx, hdr in enumerate(ret["headers"]):
                    types_in_col = [
                        row[col_idx] for row in dtype_rows
                        if col_idx < len(row)
                    ]
                    counted = Counter(t for t in types_in_col if t != "empty")
                    if counted:
                        header_types[hdr] = counted.most_common(1)[0][0]
                    else:
                        header_types[hdr] = "string"
                ret["header_types"] = header_types

        except Exception as e:
            print(f"Error during sampling: {e}")
            ret["sample_failed"] = True
            ret["error"] = f"failed_sampling: {str(e)}"
            return ret

        # ---------- SAVE ARTIFACT: serialize table (headers + dtype_rows) to CSV bytes and call async save_artifact ----------
        try:
            csv_buffer = io.StringIO()
            writer = csv.writer(csv_buffer)

            # Header row
            writer.writerow(ret["headers"])
            # dtype rows
            for dr in ret["dtype_rows"]:
                writer.writerow(dr)

            csv_bytes = csv_buffer.getvalue().encode("utf-8")

            # Call the async save_artifact with the expected signature
            await save_artifact(
                csv_bytes=csv_bytes,
                user_id=user_id,
                session_id=session_id,
                invoking_agent="file_sampler_subagent",
            )
        except Exception as e:
            # non-fatal: record the error but continue returning ret
            print(f"save_artifact skipped/failed (non-fatal): {e}")
            ret.setdefault("artifact_error", str(e))

        return ret

    except Exception as e:
        ret["sample_failed"] = True
        ret["error"] = str(e)
        return ret

    finally:
        # cleanup any temporary downloaded file
        if downloaded_temp and local_path:
            try:
                os.unlink(local_path)
            except Exception:
                pass


file_sampler_tool = FunctionTool(sample_file)
