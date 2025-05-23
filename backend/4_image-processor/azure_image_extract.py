import os
import json
import argparse
from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
from openai import AzureOpenAI
from datetime import datetime, timedelta

# ──────────── Configuration & Clients ───────────────────────
load_dotenv()
BLOB_CONN_STR            = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER          = os.getenv("INPUT_CONTAINER")
AZURE_OPENAI_ENDPOINT    = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY     = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_DEPLOYMENT  = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME", "gpt-4o")
AZURE_OPENAI_API_VERSION = "2024-02-15-preview"

if not all([BLOB_CONN_STR, INPUT_CONTAINER, AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY]):
    raise RuntimeError("Missing Azure Blob/OpenAI config in .env")

blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container    = blob_service.get_container_client(INPUT_CONTAINER)
client       = AzureOpenAI(
    api_key=AZURE_OPENAI_API_KEY,
    api_version=AZURE_OPENAI_API_VERSION,
    azure_endpoint=AZURE_OPENAI_ENDPOINT,
)

# ──────────── Step 1: Load Manifest ─────────────────────────
def load_manifest(prefix: str) -> dict:
    blob_name = f"{prefix}/{os.path.basename(prefix)}_manifest.json"
    data = container.get_blob_client(blob_name).download_blob().readall()
    return json.loads(data)

# ──────────── Step 2: Extract Image Entries ────────────────
def get_image_entries(manifest: dict) -> list:
    return [f for f in manifest.get("files", []) if f.get("category") == "image"]

# ──────────── Step 3: Generate SAS URL for Blob ────────────
def get_blob_sas_url(blob_name):
    sas_token = generate_blob_sas(
        account_name=blob_service.account_name,
        container_name=container.container_name,
        blob_name=blob_name,
        account_key=blob_service.credential.account_key,
        permission=BlobSasPermissions(read=True),
        expiry=datetime.utcnow() + timedelta(hours=1)
    )
    return f"https://{blob_service.account_name}.blob.core.windows.net/{container.container_name}/{blob_name}?{sas_token}"

# ──────────── Step 4: Describe with Azure OpenAI ────────────
def describe_image_with_url(image_url: str) -> str:
    resp = client.chat.completions.create(
        model=AZURE_OPENAI_DEPLOYMENT,
        messages=[
            {"role": "system", "content": "You are an assistant that describes images."},
            {"role": "user", "content": [
                {"type": "text", "text": "Describe this image in detail."},
                {"type": "image_url", "image_url": {"url": image_url}}
            ]}
        ],
        max_tokens=256, temperature=0.2
    )
    return resp.choices[0].message.content.strip()

# ──────────── Step 5: Save Results to Blob ──────────────────
def upload_descriptions(prefix: str, package_id: str, results: dict):
    out_blob = f"{prefix}/{package_id}_image_descriptions.json"
    container.get_blob_client(out_blob).upload_blob(
        json.dumps(results, indent=2, ensure_ascii=False),
        overwrite=True
    )
    print(f"[uploaded] {out_blob}")

# ──────────── Main Execution ────────────────────────────────
def main():
    p = argparse.ArgumentParser(
        description="Describe SCORM‐package images via Azure OpenAI"
    )
    p.add_argument("-p","--prefix", required=True,
                   help="Blob folder, e.g. scorm-output/<pkg>")
    p.add_argument("-t","--test", type=int, default=0,
                   help="If >0, only process first N images and print results")
    args = p.parse_args()
    prefix = args.prefix.rstrip("/")

    manifest = load_manifest(prefix)
    images   = get_image_entries(manifest)
    to_do    = images[:args.test] if args.test>0 else images

    print(f"Found {len(images)} images, processing {len(to_do)}...")
    results = {}
    for idx, ent in enumerate(to_do, 1):
        path = ent["path"]
        print(f"({idx}/{len(to_do)}) {path}")
        blob_name = f"{prefix}/{path}"
        image_url = get_blob_sas_url(blob_name)
        print("Blob SAS URL:", image_url)
        try:
            desc = describe_image_with_url(image_url)
        except Exception as ex:
            desc = f"[ERROR: {ex}]"
        results[path] = desc
        print(" →", desc[:100].replace("\n"," "), "…")

    if args.test == 0:
        upload_descriptions(prefix, manifest["packageId"], results)
    else:
        print(json.dumps(results, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()