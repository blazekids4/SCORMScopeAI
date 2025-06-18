import os
import json
import argparse
from typing import Any, Dict, List

from dotenv import load_dotenv
from bs4 import BeautifulSoup
from azure.storage.blob import BlobServiceClient

# ──────────── Load .env & Azure best practice ─────────────────
load_dotenv()
BLOB_CONN_STR   = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
if not BLOB_CONN_STR or not INPUT_CONTAINER:
    raise RuntimeError("Missing BLOB_CONN_STR or INPUT_CONTAINER in .env")

# Initialize once
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container    = blob_service.get_container_client(INPUT_CONTAINER)


def extract_text_from_bytes(data: bytes, ext: str) -> str:
    try:
        if ext in ("html", "xml"):
            soup = BeautifulSoup(data, "html.parser")
            return soup.get_text(separator=" ", strip=True)
        if ext == "json":
            obj = json.loads(data)
            def _flatten(o: Any) -> str:
                if isinstance(o, str):
                    return o
                if isinstance(o, dict):
                    return " ".join(_flatten(v) for v in o.values())
                if isinstance(o, list):
                    return " ".join(_flatten(v) for v in o)
                return ""
            return _flatten(obj)
        # txt, js, css, etc.
        return data.decode("utf-8", errors="ignore")
    except Exception as ex:
        return f"[error extracting {ext}: {ex}]"


def main():
    p = argparse.ArgumentParser(
        description="Extract text from SCORM blobs for LLM indexing"
    )
    p.add_argument(
        "-p", "--prefix",
        required=True,
        help="scorm-output/<packageId> folder in your blob container"
    )
    args = p.parse_args()
    prefix = args.prefix.rstrip("/")

    # 1) Download manifest
    manifest_blob = f"{prefix}/{os.path.basename(prefix)}_manifest.json"
    print(f"[1/3] Downloading manifest → {manifest_blob}")
    manifest_data = container.get_blob_client(manifest_blob).download_blob().readall()
    manifest = json.loads(manifest_data)

    # 2) Process each text file
    files      = manifest.get("files", [])
    text_files = [f for f in files if f.get("category") == "text"]
    total      = len(text_files)
    print(f"[2/3] Found {total} text files to process")

    text_index: Dict[str, str] = {}
    for idx, entry in enumerate(text_files, start=1):
        rel_path = entry["path"]
        print(f"    ({idx}/{total}) {rel_path}")
        blob_path = f"{prefix}/{rel_path}"
        raw       = container.get_blob_client(blob_path).download_blob().readall()
        ext       = entry["extension"].lower()
        text_index[rel_path] = extract_text_from_bytes(raw, ext)

    # 3) Upload the consolidated text index
    text_blob_path = f"{prefix}/{manifest['packageId']}_text.json"
    print(f"[3/3] Uploading text index → {text_blob_path}")
    container.get_blob_client(text_blob_path).upload_blob(
        json.dumps(text_index, indent=2, ensure_ascii=False),
        overwrite=True
    )

    print("[done]")


if __name__ == "__main__":
    main()
    
    
    
# python text_files_extractor.py `
#   --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS