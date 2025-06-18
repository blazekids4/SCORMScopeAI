import azure.functions as func
import logging
import os
import tempfile
import zipfile
import json
from typing import List, Dict, Tuple
from azure.storage.blob import BlobServiceClient, ContainerClient
from azure.identity import DefaultAzureCredential

app = func.FunctionApp()

# Configuration
BLOB_CONN_STR = os.environ["BLOB_CONN_STR"]
INPUT_CONTAINER = os.environ["INPUT_CONTAINER"]
OUTPUT_PREFIX = os.environ.get("OUTPUT_PREFIX", "scorm-output")

@app.blob_trigger(arg_name="myblob", 
                  path=f"{INPUT_CONTAINER}/scorm-input/{{name}}", 
                  connection="BLOB_CONN_STR")
@app.blob_output(arg_name="outputblob",
                 path=f"{INPUT_CONTAINER}/{OUTPUT_PREFIX}/{{name}}/manifest.json",
                 connection="BLOB_CONN_STR")
def process_scorm_package(myblob: func.InputStream, outputblob: func.Out[str]) -> None:
    """
    Triggered when a new SCORM package is uploaded to scorm-input/
    Processes the package and uploads extracted content to scorm-output/
    """
    logging.info(f'Processing blob: {myblob.name}, Size: {myblob.length} bytes')
    
    # Only process ZIP files
    if not myblob.name.lower().endswith('.zip'):
        logging.info(f'Skipping non-zip file: {myblob.name}')
        return
    
    try:
        # Extract package ID from blob name
        package_id = os.path.splitext(os.path.basename(myblob.name))[0]
        
        # Process the SCORM package
        with tempfile.TemporaryDirectory() as tmpdir:
            # Save blob to temp file
            zip_path = os.path.join(tmpdir, "package.zip")
            with open(zip_path, 'wb') as f:
                f.write(myblob.read())
            
            # Extract files
            extract_dir = os.path.join(tmpdir, "extracted")
            os.makedirs(extract_dir)
            
            with zipfile.ZipFile(zip_path, 'r') as z:
                z.extractall(extract_dir)
            
            # Identify file types
            file_list = identify_file_types(extract_dir)
            
            # Create manifest
            manifest = {
                "packageId": package_id,
                "sourceBlob": myblob.name,
                "processedAt": func.datetime.utcnow().isoformat(),
                "files": file_list
            }
            
            # Upload all files to blob storage
            upload_extracted_files(extract_dir, package_id)
            
            # Output manifest (using binding)
            outputblob.set(json.dumps(manifest, indent=2))
            
        logging.info(f'Successfully processed package: {package_id}')
        
    except Exception as e:
        logging.error(f'Error processing {myblob.name}: {str(e)}')
        raise


def identify_file_types(extract_dir: str) -> List[Dict]:
    """Identify and categorize files in the extracted directory"""
    mapping = {
        "html": "text", "js": "text", "css": "text", "xml": "text",
        "json": "text", "txt": "text", "pdf": "pdf",
        "png": "image", "jpg": "image", "gif": "image", "jpeg": "image",
        "mp3": "audio", "wav": "audio", "m4a": "audio",
        "mp4": "video", "mov": "video", "avi": "video", "webm": "video"
    }
    
    files = []
    for root, _, names in os.walk(extract_dir):
        for name in names:
            full_path = os.path.join(root, name)
            rel_path = os.path.relpath(full_path, extract_dir).replace("\\", "/")
            ext = os.path.splitext(name)[1].lower().lstrip(".")
            
            files.append({
                "path": rel_path,
                "extension": ext,
                "category": mapping.get(ext, "other"),
                "size": os.path.getsize(full_path)
            })
    
    return files


def upload_extracted_files(extract_dir: str, package_id: str) -> None:
    """Upload all extracted files to blob storage"""
    blob_service = BlobServiceClient.from_connection_string(BLOB_CONN_STR)
    container = blob_service.get_container_client(INPUT_CONTAINER)
    
    for root, _, names in os.walk(extract_dir):
        for name in names:
            local_path = os.path.join(root, name)
            rel_path = os.path.relpath(local_path, extract_dir).replace("\\", "/")
            blob_name = f"{OUTPUT_PREFIX}/{package_id}/{rel_path}"
            
            # Upload file
            with open(local_path, 'rb') as data:
                container.upload_blob(
                    name=blob_name, 
                    data=data, 
                    overwrite=True,
                    content_settings=get_content_settings(name)
                )
            
            logging.info(f'Uploaded: {blob_name}')


def get_content_settings(filename: str):
    """Get appropriate content type for file"""
    from azure.storage.blob import ContentSettings
    
    content_types = {
        '.html': 'text/html',
        '.css': 'text/css',
        '.js': 'application/javascript',
        '.json': 'application/json',
        '.xml': 'application/xml',
        '.pdf': 'application/pdf',
        '.png': 'image/png',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.gif': 'image/gif',
        '.mp3': 'audio/mpeg',
        '.mp4': 'video/mp4',
        '.zip': 'application/zip'
    }
    
    ext = os.path.splitext(filename)[1].lower()
    content_type = content_types.get(ext, 'application/octet-stream')
    
    return ContentSettings(content_type=content_type)