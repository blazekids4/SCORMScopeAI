import os
import time
import json
import argparse
import tempfile
from datetime import datetime, timedelta
from dotenv import load_dotenv
import azure.cognitiveservices.speech as speechsdk
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
from openai import AzureOpenAI
from pydub import AudioSegment

# ──────────── Configuration & Clients ───────────────────────
load_dotenv()

BLOB_CONN_STR = os.getenv("BLOB_CONN_STR")
INPUT_CONTAINER = os.getenv("INPUT_CONTAINER")
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME", "gpt-4o")
AZURE_OPENAI_API_VERSION = "2024-02-15-preview"
SPEECH_KEY = os.getenv("SPEECH_KEY")
SPEECH_ENDPOINT = os.getenv("SPEECH_ENDPOINT")

if not all([BLOB_CONN_STR, INPUT_CONTAINER, AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, SPEECH_KEY, SPEECH_ENDPOINT]):
    raise RuntimeError("Missing Azure config in .env")

blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
container = blob_service.get_container_client(INPUT_CONTAINER)
llm_client = AzureOpenAI(
    api_key=AZURE_OPENAI_API_KEY,
    api_version=AZURE_OPENAI_API_VERSION,
    azure_endpoint=AZURE_OPENAI_ENDPOINT,
)

# ──────────── Step 1: Load Manifest ─────────────────────────
def load_manifest(prefix: str) -> dict:
    blob_name = f"{prefix}/{os.path.basename(prefix)}_manifest.json"
    data = container.get_blob_client(blob_name).download_blob().readall()
    return json.loads(data)

# ──────────── Step 2: Extract Audio Entries ─────────────────
def get_audio_entries(manifest: dict) -> list:
    return [f for f in manifest.get("files", []) if f.get("category") == "audio"]

# ──────────── Step 3: Generate SAS URL for Blob ─────────────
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

# ──────────── Step 4: Download Audio Blob ───────────────────
def download_audio_blob(prefix: str, audio_path: str) -> str:
    blob_name = f"{prefix.rstrip('/')}/{audio_path}"
    blob_client = container.get_blob_client(blob_name)
    data = blob_client.download_blob().readall()
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(audio_path)[1])
    with open(temp_file.name, "wb") as f:
        f.write(data)
    print(f"[downloaded] {blob_name} -> {temp_file.name}")
    return temp_file.name

# ──────────── Step 4b: Convert MP3 to Mono WAV ─────────────
def convert_mp3_to_mono_wav(mp3_path):
    wav_path = mp3_path.replace('.mp3', '.wav')
    audio = AudioSegment.from_mp3(mp3_path)
    # Convert to mono
    audio = audio.set_channels(1)
    audio.export(wav_path, format="wav")
    print(f"[converted to mono wav] {mp3_path} -> {wav_path}")
    return wav_path

# ──────────── Step 5: Transcribe Audio ──────────────────────
def recognize_from_file(audio_filepath: str) -> str:
    speech_config = speechsdk.SpeechConfig(subscription=SPEECH_KEY, endpoint=SPEECH_ENDPOINT)
    speech_config.speech_recognition_language = "en-US"
    speech_config.set_property(property_id=speechsdk.PropertyId.SpeechServiceResponse_DiarizeIntermediateResults, value='true')
    audio_config = speechsdk.audio.AudioConfig(filename=audio_filepath)

    conversation_transcriber = speechsdk.transcription.ConversationTranscriber(speech_config=speech_config, audio_config=audio_config)
    transcribing_stop = False
    transcript_lines = []

    def transcribed_cb(evt: speechsdk.SpeechRecognitionEventArgs):
        if evt.result.reason == speechsdk.ResultReason.RecognizedSpeech:
            transcript_lines.append(evt.result.text)
            print(f"[transcribed] {evt.result.text}")
        elif evt.result.reason == speechsdk.ResultReason.NoMatch:
            transcript_lines.append(f"[NoMatch: {evt.result.no_match_details}]")
            print(f"[no match] {evt.result.no_match_details}")

    def stop_cb(evt: speechsdk.SessionEventArgs):
        nonlocal transcribing_stop
        print(f"[stopping] {evt}")
        transcribing_stop = True

    conversation_transcriber.transcribed.connect(transcribed_cb)
    conversation_transcriber.session_stopped.connect(stop_cb)
    conversation_transcriber.canceled.connect(stop_cb)

    conversation_transcriber.start_transcribing_async()
    while not transcribing_stop:
        time.sleep(0.5)
    conversation_transcriber.stop_transcribing_async()

    transcript = " ".join(transcript_lines)
    return transcript

# ──────────── Step 6: LLM Analysis Function ─────────────────
def analyze_transcription(transcript: str) -> str:
    resp = llm_client.chat.completions.create(
        model=AZURE_OPENAI_DEPLOYMENT,
        messages=[
            {"role": "system", "content": "You are an assistant that analyzes audio transcriptions."},
            {"role": "user", "content": f"Please analyze the following transcription and provide a detailed summary:\n\n{transcript}"}
        ],
        max_tokens=256,
        temperature=0.2
    )
    return resp.choices[0].message.content.strip()

# ──────────── Step 7: Save Results to Blob ──────────────────
def upload_audio_descriptions(prefix: str, package_id: str, results: dict):
    out_blob = f"{prefix}/{package_id}_audio_transcriptions.json"
    container.get_blob_client(out_blob).upload_blob(
        json.dumps(results, indent=2, ensure_ascii=False),
        overwrite=True
    )
    print(f"[uploaded] {out_blob}")

# ──────────── Main Execution ────────────────────────────────
def main():
    p = argparse.ArgumentParser(description="Transcribe and analyze audio files via Azure services")
    p.add_argument("-p", "--prefix", required=True, help="Blob folder, e.g. audio-input/<pkg>")
    p.add_argument("-t", "--test", type=int, default=0, help="If >0, only process first N audio files and print results")
    args = p.parse_args()
    prefix = args.prefix.rstrip("/")

    manifest = load_manifest(prefix)
    audios = get_audio_entries(manifest)
    to_do = audios[:args.test] if args.test > 0 else audios

    print(f"Found {len(audios)} audio files, processing {len(to_do)}...")
    results = {}
    for idx, ent in enumerate(to_do, 1):
        path = ent["path"]
        print(f"({idx}/{len(to_do)}) {path}")
        blob_name = f"{prefix}/{path}"
        audio_url = get_blob_sas_url(blob_name)
        print("Blob SAS URL:", audio_url)
        local_audio = None
        wav_audio = None
        try:
            local_audio = download_audio_blob(prefix, path)
            # Convert MP3 to mono WAV if needed
            if local_audio.lower().endswith('.mp3'):
                wav_audio = convert_mp3_to_mono_wav(local_audio)
                transcript = recognize_from_file(wav_audio)
            else:
                # If already wav, ensure mono
                audio = AudioSegment.from_file(local_audio)
                if audio.channels != 1:
                    wav_audio = local_audio.replace('.wav', '_mono.wav')
                    audio.set_channels(1).export(wav_audio, format="wav")
                    print(f"[converted to mono wav] {local_audio} -> {wav_audio}")
                    transcript = recognize_from_file(wav_audio)
                else:
                    transcript = recognize_from_file(local_audio)
            print("Transcript:", transcript)
            analysis = analyze_transcription(transcript)
            print("Analysis:", analysis)
            results[path] = {
                "transcript": transcript,
                "analysis": analysis,
                "download_url": audio_url
            }
        except Exception as ex:
            results[path] = {"error": str(ex)}
            print(f"[ERROR: {ex}]")
        finally:
            if local_audio and os.path.exists(local_audio):
                os.remove(local_audio)
                print(f"[removed] temporary file {local_audio}")
            if wav_audio and os.path.exists(wav_audio):
                os.remove(wav_audio)
                print(f"[removed] temporary file {wav_audio}")

    if args.test == 0:
        upload_audio_descriptions(prefix, manifest.get("packageId", "unknown"), results)
    else:
        print(json.dumps(results, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
    
    #  python azure_audio_extract.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS
    # python azure_audio_extract.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS --test 3