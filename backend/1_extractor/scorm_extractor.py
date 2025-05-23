import os
import tempfile
import zipfile
import json
from typing import List, Dict, Tuple
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

# Load environment
load_dotenv()

# Configuration
BLOB_CONN_STR   = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
OUTPUT_PREFIX   = os.getenv("OUTPUT_PREFIX", "scorm-output")  # virtual folder in the same container

# Azure Blob clients
credential   = DefaultAzureCredential()
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container    = blob_service.get_container_client(INPUT_CONTAINER)


def download_and_extract(zip_blob_name: str, extract_to: str = None) -> Tuple[str, str]:
    package_id = os.path.splitext(os.path.basename(zip_blob_name))[0]
    tmpdir     = extract_to or tempfile.mkdtemp(prefix=f"{package_id}_")
    os.makedirs(tmpdir, exist_ok=True)

    # download
    zip_path = os.path.join(tmpdir, os.path.basename(zip_blob_name))
    with open(zip_path, "wb") as f:
        f.write(container.download_blob(zip_blob_name).readall())

    # extract
    extract_dir = os.path.join(tmpdir, "extracted")
    os.makedirs(extract_dir, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as z:
        z.extractall(extract_dir)

    return package_id, extract_dir


def identify_file_types(extract_dir: str) -> List[Dict]:
    mapping = {
      "html": "text", "js": "text", "css": "text", "xml": "text",
      "json": "text", "txt": "text", "pdf": "pdf",
      "png": "image", "jpg": "image", "gif": "image",
      "mp3": "audio", "wav": "audio",
      "mp4": "video", "mov": "video"
    }
    files = []
    for root, _, names in os.walk(extract_dir):
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), extract_dir).replace("\\","/")
            ext = os.path.splitext(n)[1].lower().lstrip(".")
            files.append({"path": rel, "extension": ext, "category": mapping.get(ext,"other")})
    return files


def prepare_packages():
    blobs     = container.list_blobs(name_starts_with="scorm-input/")
    zip_files = [b.name for b in blobs if b.name.lower().endswith(".zip")]

    for zip_blob in zip_files:
        pkg_id, extract_dir = download_and_extract(zip_blob)
        file_list          = identify_file_types(extract_dir)

        # write local manifest
        manifest_local = os.path.join(extract_dir, f"{pkg_id}_manifest.json")
        with open(manifest_local, "w", encoding="utf-8") as mf:
            json.dump({"packageId": pkg_id, "files": file_list}, mf, indent=2)

        # upload everything under scorm-output/<pkg_id>/...
        for root, _, names in os.walk(extract_dir):
            for n in names:
                local_path = os.path.join(root, n)
                rel_path   = os.path.relpath(local_path, extract_dir).replace("\\","/")
                blob_name  = f"{OUTPUT_PREFIX}/{pkg_id}/{rel_path}"
                with open(local_path, "rb") as data:
                    container.upload_blob(name=blob_name, data=data, overwrite=True)

        print(f"[Uploaded] {pkg_id} → {OUTPUT_PREFIX}/{pkg_id}")

if __name__ == "__main__":
    prepare_packages()