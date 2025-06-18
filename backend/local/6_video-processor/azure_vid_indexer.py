# python azure_ai_video_indexer.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS --test 3

import os
import json
import argparse
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
from pprint import pprint

from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
from VideoIndexerClient.VidClient import VideoIndexerClient  # Use the new VidClient

# ──────────── Configuration & Clients ───────────────────────
load_dotenv()

BLOB_CONN_STR = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")

if not all([BLOB_CONN_STR, INPUT_CONTAINER]):
    raise RuntimeError("Missing required Azure Blob configuration in .env")

blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container = blob_service.get_container_client(INPUT_CONTAINER)

# Authenticate Video Indexer Client (uses .env for config)
video_indexer_client = VideoIndexerClient()

# ──────────── Step 1: Load Manifest ─────────────────────────
def load_manifest(prefix: str) -> dict:
    blob_name = f"{prefix}/{os.path.basename(prefix)}_manifest.json"
    data = container.get_blob_client(blob_name).download_blob().readall()
    return json.loads(data)

# ──────────── Step 2: Extract Video Entries ─────────────────
def get_video_entries(manifest: dict) -> list:
    video_extensions = ['.mp4', '.mov', '.avi', '.mkv']
    return [
        f for f in manifest.get("files", [])
        if os.path.splitext(f.get("path", "").lower())[1] in video_extensions or f.get("category") == "video"
    ]

# ──────────── Step 3: Generate SAS URL for Blob ─────────────
def get_blob_sas_url(blob_name: str) -> str:
    sas_token = generate_blob_sas(
        account_name=blob_service.account_name,
        container_name=container.container_name,
        blob_name=blob_name,
        account_key=blob_service.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow() + timedelta(hours=1)
    )
    return f"https://{blob_service.account_name}.blob.core.windows.net/{container.container_name}/{blob_name}?{sas_token}"

# ──────────── Step 4: Process Video with Azure Video Indexer ─
def wait_for_video_indexing(video_id: str, poll_interval: int = 30, timeout: int = 1800) -> dict:
    """
    Polls Azure Video Indexer until the video is fully processed or timeout is reached.
    Returns the final insights dict.
    """
    start_time = time.time()
    while True:
        insights = video_indexer_client.get_video_index(video_id)
        state = insights.get("state")
        print(f"Video {video_id} state: {state}")
        if state == "Processed":
            return insights
        if time.time() - start_time > timeout:
            raise TimeoutError(f"Video indexing timed out after {timeout} seconds for video {video_id}")
        time.sleep(poll_interval)

def process_video(video_name: str, video_url: str) -> dict:
    # Upload video and get video ID
    upload_response = video_indexer_client.upload_video_url(video_name, video_url)
    video_id = upload_response.get("id")
    if not video_id:
        raise Exception("Failed to get video ID from upload response.")
    print(f"Uploaded video, ID: {video_id}")

    # Poll for processing completion
    insights = wait_for_video_indexing(video_id)
    return insights

# ──────────── Step 5: Upload Results to Blob ─────────────────
def upload_video_insights(prefix: str, package_id: str, results: dict):
    out_blob = f"{prefix}/{package_id}_video_indexer_results.json"
    container.get_blob_client(out_blob).upload_blob(
        json.dumps(results, indent=2, ensure_ascii=False),
        overwrite=True
    )
    print(f"[uploaded] {out_blob}")

# ──────────── Main Execution ──────────────────────────────────
def main():
    p = argparse.ArgumentParser(description="Index and analyze videos via Azure Video Indexer")
    p.add_argument("-p", "--prefix", required=True, help="Blob folder, e.g. scorm-output/YourPackageId")
    p.add_argument("-t", "--test", type=int, default=0, help="If >0, only process first N video files and print results")
    args = p.parse_args()
    prefix = args.prefix.rstrip("/")

    manifest = load_manifest(prefix)
    videos = get_video_entries(manifest)
    to_do = videos[:args.test] if args.test > 0 else videos

    print(f"Found {len(videos)} video files, processing {len(to_do)}...")
    results = {}
    for idx, entry in enumerate(to_do, 1):
        path = entry.get("path")
        print(f"({idx}/{len(to_do)}) Processing {path}")
        blob_name = f"{prefix}/{path}"
        video_url = get_blob_sas_url(blob_name)
        print("Blob SAS URL:", video_url)
        try:
            insights = process_video(os.path.basename(path), video_url)
            print("Video Insights:")
            pprint(insights)
            results[path] = insights
        except Exception as ex:
            results[path] = {"error": str(ex)}
            print(f"[ERROR: {ex}]")
    if args.test == 0:
        package_id = manifest.get("packageId", "unknown")
        upload_video_insights(prefix, package_id, results)
    else:
        print(json.dumps(results, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()