import os
import json
import argparse
from typing import Any, Dict, List

from dotenv import load_dotenv
from azure.core.credentials import AzureKeyCredential
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeResult
from azure.storage.blob import BlobServiceClient

# ──────────── Load .env & Azure best practice ─────────────────
load_dotenv()
BLOB_CONN_STR   = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
AZURE_DOC_INTEL_ENDPOINT = os.getenv("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT")
AZURE_DOC_INTEL_KEY      = os.getenv("AZURE_DOCUMENT_INTELLIGENCE_KEY")

if not all([BLOB_CONN_STR, INPUT_CONTAINER, AZURE_DOC_INTEL_ENDPOINT, AZURE_DOC_INTEL_KEY]):
    raise RuntimeError("Missing one of BLOB_CONN_STR, INPUT_CONTAINER, "
                       "AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT or AZURE_DOCUMENT_INTELLIGENCE_KEY in .env")

# initialize blob client
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container    = blob_service.get_container_client(INPUT_CONTAINER)

# initialize Document Intelligence client
doc_client = DocumentIntelligenceClient(
    endpoint=AZURE_DOC_INTEL_ENDPOINT,
    credential=AzureKeyCredential(AZURE_DOC_INTEL_KEY)
)


def extract_layout_from_pdf(data: bytes) -> Dict[str, Any]:
    """
    Submit bytes to the 'prebuilt-layout' model and return the analyzed result as a dict.
    """
    poller: AnalyzeResult = doc_client.begin_analyze_document(
        "prebuilt-layout",
        data
    )
    result = poller.result()
    return result.to_dict()


def main():
    p = argparse.ArgumentParser(
        description="Find PDFs in SCORM manifest, run Document Intelligence, and save JSON."
    )
    p.add_argument(
        "-p", "--prefix",
        required=True,
        help="Blob prefix (e.g. scorm-output/<packageId>) to scan for .pdf files"
    )
    args = p.parse_args()
    prefix = args.prefix.rstrip("/")

    # 1) Download manifest
    manifest_blob = f"{prefix}/{os.path.basename(prefix)}_manifest.json"
    print(f"[1/4] Downloading manifest → {manifest_blob}")
    manifest_data = container.get_blob_client(manifest_blob).download_blob().readall()
    manifest = json.loads(manifest_data)

    # 2) Find all PDFs in the manifest
    files = manifest.get("files", [])
    pdf_files = [f for f in files if f.get("extension", "").lower() == "pdf"]
    total = len(pdf_files)
    print(f"[2/4] Found {total} PDF files in manifest to analyze")

    # 3) Process each PDF
    for idx, entry in enumerate(pdf_files, start=1):
        rel_path = entry["path"]
        print(f"    ({idx}/{total}) processing {rel_path}")
        blob_path = f"{prefix}/{rel_path}"
        blob_client = container.get_blob_client(blob_path)
        pdf_bytes = blob_client.download_blob().readall()

        # 4) extract layout
        layout_dict = extract_layout_from_pdf(pdf_bytes)

        # 5) upload the JSON result
        base = os.path.splitext(os.path.basename(rel_path))[0]
        json_blob = f"{prefix}/{base}_layout.json"
        print(f"        uploading result → {json_blob}")
        out_client = container.get_blob_client(json_blob)
        out_client.upload_blob(
            json.dumps(layout_dict, indent=2),
            overwrite=True
        )

    print("[done] all PDFs analyzed and JSON uploaded")


if __name__ == "__main__":
    main()