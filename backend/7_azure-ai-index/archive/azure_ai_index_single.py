import json
import os
import uuid
from dotenv import load_dotenv
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient

# Load environment variables
load_dotenv()
endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
key = os.getenv("AZURE_SEARCH_KEY")
index_name = os.getenv("AZURE_SEARCH_INDEX")

# Initialize Azure Search client
search_client = SearchClient(endpoint=endpoint, index_name=index_name, credential=AzureKeyCredential(key))

def load_json(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def create_documents():
    documents = []
    base_path = os.path.join("data", "input")
    # Load and process each file with the new base path
    files = {
        "text": os.path.join(base_path, "ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS_text.json"),
        "audio": os.path.join(base_path, "ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS_audio_transcriptions.json"),
        "video": os.path.join(base_path, "ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS_video_indexer_results.json"),
        "images": os.path.join(base_path, "ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS_image_descriptions.json"),
        "manifest": os.path.join(base_path, "ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS_manifest.json")
    }

    # Example: Process audio transcripts
    audio_data = load_json(files["audio"])
    for file_name, content in audio_data.items():
        documents.append({
            "id": str(uuid.uuid4()),
            "content_type": "audio",
            "source_file": file_name,
            "title": file_name,
            "transcript": content.get("transcript"),
            "description": content.get("analysis"),
            "media_url": content.get("download_url"),
            "language": "en"
        })

    # Repeat similar logic for other files...

    return documents

def upload_documents(docs):
    result = search_client.upload_documents(documents=docs)
    print(f"Uploaded {len(result)} documents.")
    for r in result:
        print(f" - {r['key']}: {r['status']}")

if __name__ == "__main__":
    docs = create_documents()
    upload_documents(docs)
