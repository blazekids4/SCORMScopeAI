import os
import tempfile
import zipfile
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from scorm_processors import dispatch_blob

# Load environment variables
BLOB_CONN_STR = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER", "scorm-input")

# Authenticate and create Blob client
credential = DefaultAzureCredential()
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container_client = blob_service.get_container_client(INPUT_CONTAINER)


def main():
    # 1. Discover SCORM ZIP packages
    blobs = container_client.list_blobs()
    zip_blobs = [b for b in blobs if b.name.lower().endswith('.zip')]

    for blob_item in zip_blobs:
        zip_name = os.path.basename(blob_item.name)
        package_id, _ = os.path.splitext(zip_name)
        print(f"Processing package: {package_id}")

        # 2. Download ZIP to temp file
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = os.path.join(tmpdir, zip_name)
            with open(zip_path, 'wb') as f:
                download_stream = container_client.download_blob(blob_item.name)
                f.write(download_stream.readall())

            # 3. Unzip into extraction directory
            extract_dir = os.path.join(tmpdir, 'extracted')
            os.makedirs(extract_dir, exist_ok=True)
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)

            # 4. Walk tree & dispatch each file
            for root, _, files in os.walk(extract_dir):
                for filename in files:
                    file_full = os.path.join(root, filename)
                    rel_path = os.path.relpath(file_full, extract_dir)
                    print(f"  - Dispatching file: {rel_path}")
                    # Dispatch based on extension
                    dispatch_blob(package_id, rel_path)

        print(f"Completed package: {package_id}\n")


if __name__ == "__main__":
    main()
