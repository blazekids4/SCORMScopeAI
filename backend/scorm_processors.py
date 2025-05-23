import os
import json
import tempfile
import time
import numpy as np
from bs4 import BeautifulSoup

from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from azure.ai.documentintelligence import DocumentAnalysisClient
from azure.search.documents import SearchClient
from azure.cognitiveservices.speech import SpeechConfig, SpeechRecognizer, AudioConfig
from video_indexer import VideoIndexer

# Environment configuration
BLOB_CONN_STR = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER", "scorm-input")
OUTPUT_CONTAINER = os.getenv("OUTPUT_CONTAINER", "scorm-output")

# Azure credentials
credential = DefaultAzureCredential()

# Blob service client
blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)

# Document Intelligence (formerly Form Recognizer)
DI_ENDPOINT = os.getenv("DOCUMENT_INTELLIGENCE_ENDPOINT")
di_client = DocumentAnalysisClient(endpoint=DI_ENDPOINT, credential=credential)

# Video Indexer client
VI_SUB_KEY = os.getenv("VI_SUBSCRIPTION_KEY")
VI_LOCATION = os.getenv("VI_LOCATION", "trial")
VI_ACCOUNT_ID = os.getenv("VI_ACCOUNT_ID")
video_indexer_client = VideoIndexer(
    vi_subscription_key=VI_SUB_KEY,
    vi_location=VI_LOCATION,
    vi_account_id=VI_ACCOUNT_ID
)

# Cognitive Search client for vector indexing
SEARCH_ENDPOINT = os.getenv("SEARCH_ENDPOINT")
SEARCH_INDEX = os.getenv("SEARCH_INDEX")
search_client = SearchClient(
    endpoint=SEARCH_ENDPOINT,
    index_name=SEARCH_INDEX,
    credential=credential
)

# OpenAI configuration (for embeddings)
import openai
openai.api_key = os.getenv("OPENAI_API_KEY")


def upload_json(package_id: str, blob_path: str, payload: dict):
    """
    Upload JSON to <package_id>/<blob_path>.json in OUTPUT_CONTAINER
    """
    blob = blob_service.get_blob_client(
        container=OUTPUT_CONTAINER,
        blob=f"{package_id}/{blob_path}.json"
    )
    blob.upload_blob(json.dumps(payload), overwrite=True)


def process_text_blob(package_id: str, blob_name: str):
    """Handle HTML, XML, CSS, JS, JSON, TXT, XSD as text"""
    client = blob_service.get_blob_client(INPUT_CONTAINER, blob_name)
    raw = client.download_blob().readall()
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        soup = BeautifulSoup(raw, "html.parser")
        text = soup.get_text(separator=" ", strip=True)
    payload = {"packageId": package_id, "filePath": blob_name, "content": text, "metadata": {"type": "text"}}
    upload_json(package_id, blob_name, payload)


def process_pdf_blob(package_id: str, blob_name: str):
    """Handle PDF via Document Intelligence prebuilt-layout"""
    client = blob_service.get_blob_client(INPUT_CONTAINER, blob_name)
    pdf_bytes = client.download_blob().readall()
    poller = di_client.begin_analyze_document("prebuilt-layout", pdf_bytes)
    result = poller.result()
    lines = [line.content for page in result.pages for line in page.lines]
    text = "\n".join(lines)
    payload = {"packageId": package_id, "filePath": blob_name, "content": text, "metadata": {"type": "pdf"}}
    upload_json(package_id, blob_name, payload)


def process_image_blob(package_id: str, blob_name: str):
    """Handle images via Document Intelligence prebuilt-read"""
    client = blob_service.get_blob_client(INPUT_CONTAINER, blob_name)
    img_bytes = client.download_blob().readall()
    poller = di_client.begin_analyze_document("prebuilt-read", img_bytes)
    result = poller.result()
    lines = [line.content for page in result.pages for line in page.lines]
    text = "\n".join(lines)
    payload = {"packageId": package_id, "filePath": blob_name, "content": text, "metadata": {"type": "image"}}
    upload_json(package_id, blob_name, payload)


def process_audio_blob(package_id: str, blob_name: str):
    """Handle audio (MP3, WAV, M4A) via Azure Speech to Text"""
    client = blob_service.get_blob_client(INPUT_CONTAINER, blob_name)
    with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(blob_name)[1]) as tmp:
        tmp.write(client.download_blob().readall())
        tmp_path = tmp.name

    # Speech configuration
    speech_key = os.getenv("SPEECH_KEY")
    speech_region = os.getenv("SPEECH_REGION")
    speech_config = SpeechConfig(subscription=speech_key, region=speech_region)
    audio_config = AudioConfig(filename=tmp_path)
    recognizer = SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)
    result = recognizer.recognize_once()

    if result.reason == result.Reason.RecognizedSpeech:
        text = result.text
    else:
        text = ""

    payload = {"packageId": package_id, "filePath": blob_name, "content": text, "metadata": {"type": "audio"}}
    upload_json(package_id, blob_name, payload)


def process_video_blob(package_id: str, blob_name: str):
    """Handle video via Video Indexer transcript"""
    client = blob_service.get_blob_client(INPUT_CONTAINER, blob_name)
    with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(blob_name)[1]) as tmp:
        tmp.write(client.download_blob().readall())
        tmp_path = tmp.name
    video_id = video_indexer_client.upload_to_video_indexer(
        input_filename=tmp_path,
        video_name=blob_name,
        video_language="English"
    )
    info = video_indexer_client.get_video_info(video_id, video_language="English")
    while info.get("state") != "Processed":
        time.sleep(5)
        info = video_indexer_client.get_video_info(video_id, video_language="English")
    transcript_items = info.get("videos", [])[0].get("insights", {}).get("transcript", [])
    text = "\n".join(item.get("text", "") for item in transcript_items)
    payload = {"packageId": package_id, "filePath": blob_name, "content": text, "metadata": {"type": "video"}}
    upload_json(package_id, blob_name, payload)


def dispatch_blob(package_id: str, blob_name: str):
    """Route blob to appropriate processor based on extension"""
    ext = os.path.splitext(blob_name)[1].lower().strip('.')
    if ext in ["html", "htm", "xml", "css", "js", "json", "txt", "xsd"]:
        process_text_blob(package_id, blob_name)
    elif ext == "pdf":
        process_pdf_blob(package_id, blob_name)
    elif ext in ["png", "jpg", "jpeg", "gif", "bmp", "svg"]:
        process_image_blob(package_id, blob_name)
    elif ext in ["mp3", "wav", "m4a"]:
        process_audio_blob(package_id, blob_name)
    elif ext in ["mp4", "mov", "avi", "webm", "mkv"]:
        process_video_blob(package_id, blob_name)
    else:
        print(f"Skipping unsupported file type: {blob_name}")

# Example:
# dispatch_blob("pkg1", "pkg1/index.html")
# dispatch_blob("pkg1", "pkg1/external_files/alcohol_and_drug_policy.pdf")
# dispatch_blob("pkg1", "pkg1/story_content/intro.mp3")
# dispatch_blob("pkg1", "pkg1/mobile/6T8epgMvXsJ_80_P_0_0_799_451.jpg")
