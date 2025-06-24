# Quick patch to fix video data structure handling
import os
import json
import hashlib
from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path
import logging
import time
import threading
import tiktoken

from dotenv import load_dotenv
from azure.storage.blob import BlobServiceClient
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential
from openai import AzureOpenAI
from tqdm import tqdm

load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class MultimediaIndexerFixed:
    def __init__(self, index_name: str = "suncor-scorm-content"):
        """Initialize the multimedia indexer"""
        # Azure Storage settings
        self.blob_conn_str = os.getenv("BLOB_CONN_STR")
        self.container_name = os.getenv("INPUT_CONTAINER")
        
        # Azure Search settings
        self.search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
        self.search_key = os.getenv("AZURE_SEARCH_KEY")
        self.index_name = index_name
        
        # Azure OpenAI settings
        self.openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        self.openai_key = os.getenv("AZURE_OPENAI_API_KEY")
        self.embedding_deployment = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-ada-002")
        self.openai_api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-06-01")
        
        if not all([self.blob_conn_str, self.container_name, self.search_endpoint, 
                    self.search_key, self.openai_endpoint, self.openai_key]):
            raise ValueError("Missing required environment variables")
        
        # Initialize clients
        self.blob_service = BlobServiceClient.from_connection_string(self.blob_conn_str)
        self.container = self.blob_service.get_container_client(self.container_name)
        
        self.search_client = SearchClient(
            endpoint=self.search_endpoint,
            index_name=self.index_name,
            credential=AzureKeyCredential(self.search_key)
        )
        
        self.openai_client = AzureOpenAI(
            api_version=self.openai_api_version,
            azure_endpoint=self.openai_endpoint,
            api_key=self.openai_key
        )
        
        # Initialize tokenizer
        self.encoding = tiktoken.encoding_for_model("gpt-4o")
        
        # Chunking parameters
        self.chunk_size = 1000 
        self.chunk_overlap = 200 
        
        # Rate limiting for embeddings
        self.embedding_semaphore = threading.Semaphore(5)
        self.embedding_delay = 0.1
        
        # Track processed content
        self.processed_multimedia = set()
    
    def safe_string(self, value: Any, default: str = "") -> str:
        """Ensure a value is a non-null string"""
        if value is None:
            return default
        return str(value).strip() if str(value).strip() else default
    
    def safe_list(self, value: Any) -> List[str]:
        """Ensure a value is a list of non-empty strings"""
        if not value or not isinstance(value, list):
            return []
        return [str(item).strip() for item in value if item is not None and str(item).strip()]
    
    def generate_embedding(self, text: str, max_retries: int = 3) -> Optional[List[float]]:
        """Generate embedding for text with retry logic"""
        with self.embedding_semaphore:
            for attempt in range(max_retries):
                try:
                    # Truncate text if too long
                    tokens = self.encoding.encode(text)
                    if len(tokens) > 8191:
                        text = self.encoding.decode(tokens[:8191])
                    
                    response = self.openai_client.embeddings.create(
                        input=text,
                        model=self.embedding_deployment
                    )
                    
                    # Rate limiting
                    time.sleep(self.embedding_delay)
                    
                    return response.data[0].embedding
                    
                except Exception as e:
                    logger.warning(f"Embedding generation attempt {attempt + 1} failed: {e}")
                    if attempt < max_retries - 1:
                        time.sleep(2 ** attempt)
                    else:
                        logger.error(f"Failed to generate embedding after {max_retries} attempts")
                        return None
    
    def chunk_text(self, text: str) -> List[Dict[str, Any]]:
        """Chunk text into overlapping segments"""
        if not text:
            return []
            
        tokens = self.encoding.encode(text)
        
        if len(tokens) <= self.chunk_size:
            return [{
                'text': text,
                'chunk_index': 0,
                'total_chunks': 1,
                'start_token': 0,
                'end_token': len(tokens)
            }]
        
        chunks = []
        start = 0
        chunk_index = 0
        
        while start < len(tokens):
            end = min(start + self.chunk_size, len(tokens))
            chunk_tokens = tokens[start:end]
            chunk_text = self.encoding.decode(chunk_tokens)
            
            chunks.append({
                'text': chunk_text,
                'chunk_index': chunk_index,
                'total_chunks': -1,
                'start_token': start,
                'end_token': end
            })
            
            start = end - self.chunk_overlap if end < len(tokens) else end
            chunk_index += 1
        
        # Update total chunks
        total_chunks = len(chunks)
        for chunk in chunks:
            chunk['total_chunks'] = total_chunks
        
        return chunks
    
    def generate_document_id(self, package_id: str, file_path: str, 
                           chunk_index: Optional[int] = None, content_type: str = "") -> str:
        """Generate a unique document ID"""
        base_string = f"{content_type}:{package_id}:{file_path}"
        if chunk_index is not None:
            base_string += f":{chunk_index}"
        return hashlib.md5(base_string.encode()).hexdigest()
    
    def create_multimedia_document(self, package_id: str, package_title: str,
                                 file_path: str, content: str, content_type: str,
                                 chunk_index: int, total_chunks: int, 
                                 metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Create a search document for multimedia content with null safety"""
        
        doc_id = self.generate_document_id(package_id, file_path, chunk_index, content_type)
        
        # Generate embedding
        embedding = self.generate_embedding(content)
        
        # Use safe string methods to prevent null values
        safe_package_id = self.safe_string(package_id, "unknown")
        safe_package_title = self.safe_string(package_title, safe_package_id)
        safe_file_path = self.safe_string(file_path, "unknown")
        safe_content = self.safe_string(content, "")
        safe_content_type = self.safe_string(content_type, "multimedia")
        
        doc = {
            "@search.action": "upload",
            "id": doc_id,
            "packageId": safe_package_id,
            "packageTitle": safe_package_title,
            "filePath": safe_file_path,
            "fileName": self.safe_string(os.path.basename(safe_file_path), "unknown"),
            "contentType": safe_content_type,
            "fileExtension": self.safe_string(os.path.splitext(safe_file_path)[1].lower(), ""),
            "content": safe_content,
            "chunkIndex": chunk_index,
            "totalChunks": total_chunks,
            "processingTimestamp": datetime.utcnow().isoformat() + "Z",
            "lastUpdated": datetime.utcnow().isoformat() + "Z",
            "metadata": json.dumps(metadata) if metadata else "{}"
        }
        
        # Add optional fields with safe handling
        if metadata.get("duration"):
            try:
                doc["duration"] = float(metadata["duration"])
            except (ValueError, TypeError):
                pass  # Don't include duration if invalid
        
        # Handle language safely
        language = self.safe_string(metadata.get("language", ""))
        if language:
            doc["language"] = language
        
        # Handle keywords safely
        keywords = self.safe_list(metadata.get("keywords", []))
        if keywords:
            doc["keywords"] = keywords
        
        # Handle topics safely
        topics = self.safe_list(metadata.get("topics", []))
        if topics:
            doc["topics"] = topics
        
        # Add embedding
        if embedding:
            doc["contentVector"] = embedding
        
        return doc
    
    def process_audio_transcriptions(self, package_name: str, transcription_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Process audio transcription files"""
        documents = []
        
        logger.info(f"  📝 Processing audio data structure for {package_name}")
        
        # The structure is: {"audio_files": {filepath: {transcription: {text: "..."}}}}
        audio_files = transcription_data.get("audio_files", {})
        
        if not audio_files:
            logger.warning(f"  ⚠️ No audio_files found in transcription data for {package_name}")
            return documents
        
        logger.info(f"  🎵 Found {len(audio_files)} audio files to process")
        
        for audio_file, audio_info in audio_files.items():
            # Extract transcription text safely
            transcription_data_inner = audio_info.get("transcription", {})
            transcription_text = self.safe_string(transcription_data_inner.get("text", ""))
            
            if not transcription_text:
                logger.warning(f"    ⚠️ No transcription text found for {audio_file}")
                continue
            
            logger.info(f"    📝 Transcription length: {len(transcription_text)} characters")
            
            # Chunk the transcription
            text_chunks = self.chunk_text(transcription_text)
            logger.info(f"    🔧 Created {len(text_chunks)} chunks")
            
            for chunk_info in text_chunks:
                metadata = {
                    "source_file": self.safe_string(audio_file),
                    "total_chunks": chunk_info['total_chunks'],
                    "duration": audio_info.get("duration", 0),
                    "language": self.safe_string(transcription_data_inner.get("language", "")),
                    "confidence": transcription_data_inner.get("confidence", 0),
                    "file_type": "audio"
                }
                
                doc = self.create_multimedia_document(
                    package_id=self.safe_string(package_name),
                    package_title=self.safe_string(package_name),
                    file_path=self.safe_string(audio_file),
                    content=chunk_info['text'],
                    content_type="audio",
                    chunk_index=chunk_info['chunk_index'],
                    total_chunks=chunk_info['total_chunks'],
                    metadata=metadata
                )
                
                documents.append(doc)
        
        logger.info(f"  ✅ Created {len(documents)} audio documents for {package_name}")
        return documents
    
    def process_video_insights_format1(self, package_name: str, video_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Process video insights format 1: {"videos": {filepath: {transcript: "...", keywords: [], topics: []}}}"""
        documents = []
        
        logger.info(f"  🎬 Processing video insights format 1 for {package_name}")
        
        videos = video_data.get("videos", {})
        
        if not videos:
            logger.warning(f"  ⚠️ No videos found in video data for {package_name}")
            return documents
        
        logger.info(f"  🎥 Found {len(videos)} videos to process")
        
        for video_file, video_info in videos.items():
            # Direct access to transcript (not nested under insights)
            transcript = self.safe_string(video_info.get("transcript", ""))
            
            if not transcript:
                logger.warning(f"    ⚠️ No transcript found for {video_file}")
                continue
            
            logger.info(f"    📝 Transcript length: {len(transcript)} characters")
            
            # Chunk the transcript
            text_chunks = self.chunk_text(transcript)
            logger.info(f"    🔧 Created {len(text_chunks)} chunks")
            
            for chunk_info in text_chunks:
                metadata = {
                    "source_file": self.safe_string(video_file),
                    "total_chunks": chunk_info['total_chunks'],
                    "duration": video_info.get("duration", 0),
                    "language": self.safe_string(video_info.get("language", "")),
                    "videoId": self.safe_string(video_info.get("video_id", "")),
                    "file_type": "video"
                }
                
                # Add keywords and topics safely (direct access, not nested)
                if video_info.get("keywords"):
                    # Handle both {name: "keyword"} and null keyword objects
                    keyword_names = []
                    for kw in video_info["keywords"][:10]:
                        if isinstance(kw, dict) and kw.get("name"):
                            keyword_names.append(kw["name"])
                    metadata["keywords"] = keyword_names
                
                if video_info.get("topics"):
                    topic_names = []
                    for topic in video_info["topics"][:10]:
                        if isinstance(topic, dict) and topic.get("name"):
                            topic_names.append(topic["name"])
                    metadata["topics"] = topic_names
                
                doc = self.create_multimedia_document(
                    package_id=self.safe_string(package_name),
                    package_title=self.safe_string(package_name),
                    file_path=self.safe_string(video_file),
                    content=chunk_info['text'],
                    content_type="video",
                    chunk_index=chunk_info['chunk_index'],
                    total_chunks=chunk_info['total_chunks'],
                    metadata=metadata
                )
                
                documents.append(doc)
        
        logger.info(f"  ✅ Created {len(documents)} video documents for {package_name}")
        return documents
    
    def process_video_transcripts_format2(self, package_name: str, transcript_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Process video transcripts format 2: {"transcripts": {filepath: "transcript text"}}"""
        documents = []
        
        logger.info(f"  📝 Processing video transcripts format 2 for {package_name}")
        
        transcripts = transcript_data.get("transcripts", {})
        
        if not transcripts:
            logger.warning(f"  ⚠️ No transcripts found in transcript data for {package_name}")
            return documents
        
        logger.info(f"  🎥 Found {len(transcripts)} video transcripts to process")
        
        for video_file, transcript_text in transcripts.items():
            transcript = self.safe_string(transcript_text)
            
            if not transcript:
                logger.warning(f"    ⚠️ No transcript text found for {video_file}")
                continue
            
            logger.info(f"    📝 Transcript length: {len(transcript)} characters")
            
            # Chunk the transcript
            text_chunks = self.chunk_text(transcript)
            logger.info(f"    🔧 Created {len(text_chunks)} chunks")
            
            for chunk_info in text_chunks:
                metadata = {
                    "source_file": self.safe_string(video_file),
                    "total_chunks": chunk_info['total_chunks'],
                    "file_type": "video_transcript"
                }
                
                doc = self.create_multimedia_document(
                    package_id=self.safe_string(package_name),
                    package_title=self.safe_string(package_name),
                    file_path=self.safe_string(video_file),
                    content=chunk_info['text'],
                    content_type="video",
                    chunk_index=chunk_info['chunk_index'],
                    total_chunks=chunk_info['total_chunks'],
                    metadata=metadata
                )
                
                documents.append(doc)
        
        logger.info(f"  ✅ Created {len(documents)} video transcript documents for {package_name}")
        return documents
    
    def find_multimedia_reports(self) -> Dict[str, List[str]]:
        """Find all multimedia processing reports"""
        reports = {"audio": [], "video": []}
        
        logger.info("🔍 Searching for multimedia reports...")
        
        # List all blobs to find reports
        blob_count = 0
        for blob in self.container.list_blobs():
            blob_count += 1
            blob_name = blob.name
            
            # Look for audio processing reports
            if "audio_processing_master_report" in blob_name and blob_name.endswith(".json"):
                reports["audio"].append(blob_name)
                logger.info(f"📻 Found audio report: {blob_name}")
            
            # Look for video processing reports  
            if "video_processing_master_report" in blob_name and blob_name.endswith(".json"):
                reports["video"].append(blob_name)
                logger.info(f"🎥 Found video report: {blob_name}")
        
        logger.info(f"📊 Scanned {blob_count} blobs total")
        logger.info(f"📊 Found {len(reports['audio'])} audio reports and {len(reports['video'])} video reports")
        return reports
    
    def index_multimedia_content(self):
        """Index all multimedia content"""
        logger.info("🎬 Starting multimedia content indexing...")
        
        # Find all multimedia reports
        reports = self.find_multimedia_reports()
        
        if not reports["audio"] and not reports["video"]:
            logger.error("❌ No multimedia reports found!")
            return
        
        all_documents = []
        
        # Process audio reports
        for audio_report_path in reports["audio"]:
            logger.info(f"📻 Processing audio report: {audio_report_path}")
            
            try:
                # Load the master report
                audio_report = json.loads(
                    self.container.get_blob_client(audio_report_path).download_blob().readall()
                )
                
                logger.info(f"📊 Audio report has {len(audio_report.get('unified_transcriptions', []))} packages")
                
                # Process each package's transcriptions
                for transcript_info in audio_report.get("unified_transcriptions", []):
                    package_name = transcript_info["package"].split("/")[-1]
                    transcription_blob = transcript_info.get("unified_transcriptions")
                    
                    if transcription_blob:
                        logger.info(f"  📝 Processing transcriptions for {package_name}")
                        
                        try:
                            # Load transcription data
                            transcription_data = json.loads(
                                self.container.get_blob_client(transcription_blob).download_blob().readall()
                            )
                            
                            # Process transcriptions
                            docs = self.process_audio_transcriptions(package_name, transcription_data)
                            all_documents.extend(docs)
                            
                            logger.info(f"    ✅ Created {len(docs)} audio documents")
                        
                        except Exception as e:
                            logger.error(f"    ❌ Error processing transcriptions for {package_name}: {e}")
                    else:
                        logger.warning(f"  ⚠️ No unified_transcriptions blob for {package_name}")
                
            except Exception as e:
                logger.error(f"❌ Error processing audio report {audio_report_path}: {e}")
        
        # Process video reports
        for video_report_path in reports["video"]:
            logger.info(f"🎥 Processing video report: {video_report_path}")
            
            try:
                # Load the master report
                video_report = json.loads(
                    self.container.get_blob_client(video_report_path).download_blob().readall()
                )
                
                logger.info(f"📊 Video report has {len(video_report.get('unified_insights', []))} packages")
                
                # Process each package's insights
                for insight_info in video_report.get("unified_insights", []):
                    package_name = insight_info["package"].split("/")[-1]
                    
                    # Process both unified insights and transcripts
                    insights_blob = insight_info.get("unified_insights")
                    transcripts_blob = insight_info.get("transcripts")
                    
                    if insights_blob:
                        logger.info(f"  🔍 Processing video insights for {package_name}")
                        
                        try:
                            # Load video insights data
                            insights_data = json.loads(
                                self.container.get_blob_client(insights_blob).download_blob().readall()
                            )
                            
                            # Process insights (format 1)
                            docs = self.process_video_insights_format1(package_name, insights_data)
                            all_documents.extend(docs)
                            
                            logger.info(f"    ✅ Created {len(docs)} video insight documents")
                        
                        except Exception as e:
                            logger.error(f"    ❌ Error processing insights for {package_name}: {e}")
                    
                    if transcripts_blob:
                        logger.info(f"  📝 Processing video transcripts for {package_name}")
                        
                        try:
                            # Load video transcript data
                            transcript_data = json.loads(
                                self.container.get_blob_client(transcripts_blob).download_blob().readall()
                            )
                            
                            # Process transcripts (format 2)
                            docs = self.process_video_transcripts_format2(package_name, transcript_data)
                            all_documents.extend(docs)
                            
                            logger.info(f"    ✅ Created {len(docs)} video transcript documents")
                        
                        except Exception as e:
                            logger.error(f"    ❌ Error processing transcripts for {package_name}: {e}")
                    
                    if not insights_blob and not transcripts_blob:
                        logger.warning(f"  ⚠️ No unified_insights or transcripts blob for {package_name}")
                
            except Exception as e:
                logger.error(f"❌ Error processing video report {video_report_path}: {e}")
        
        if not all_documents:
            logger.warning("⚠️ No multimedia documents found to index!")
            return
        
        # Debug: Log a sample document to check for null values
        if all_documents:
            logger.info(f"🔍 Sample document structure:")
            sample_doc = all_documents[0]
            for key, value in sample_doc.items():
                if value is None:
                    logger.warning(f"  ⚠️ NULL VALUE: {key} = {value}")
                else:
                    logger.info(f"  ✅ {key} = {type(value).__name__}: {str(value)[:50]}...")
        
        # Index documents in batches
        logger.info(f"🚀 Indexing {len(all_documents)} multimedia documents...")
        
        batch_size = 10  # Smaller batches for debugging
        total_succeeded = 0
        total_failed = 0
        
        # Create batches
        batches = [all_documents[i:i + batch_size] for i in range(0, len(all_documents), batch_size)]
        
        # Process batches with progress bar
        with tqdm(total=len(all_documents), desc="Indexing multimedia") as pbar:
            for batch_num, batch in enumerate(batches):
                pbar.set_description(f"Indexing batch {batch_num + 1}/{len(batches)}")
                
                try:
                    # Upload documents
                    upload_results = self.search_client.upload_documents(documents=batch)
                    
                    # Count results
                    batch_succeeded = 0
                    batch_failed = 0
                    
                    for result in upload_results:
                        if result.succeeded:
                            batch_succeeded += 1
                        else:
                            batch_failed += 1
                            logger.error(f"Failed to index {result.key}: {result.error_message}")
                    
                    total_succeeded += batch_succeeded
                    total_failed += batch_failed
                    
                    pbar.update(len(batch))
                    pbar.set_postfix({
                        "succeeded": total_succeeded, 
                        "failed": total_failed
                    })
                    
                    # Rate limiting
                    time.sleep(0.5)
                    
                except Exception as e:
                    logger.error(f"Error uploading batch {batch_num + 1}: {e}")
                    total_failed += len(batch)
                    pbar.update(len(batch))
        
        logger.info(f"\n✅ Multimedia indexing complete!")
        logger.info(f"  - Documents indexed: {total_succeeded}")
        logger.info(f"  - Failed documents: {total_failed}")
        if len(all_documents) > 0:
            logger.info(f"  - Success rate: {(total_succeeded / len(all_documents) * 100):.1f}%")
        
        # Save report
        report = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "total_multimedia_documents": len(all_documents),
            "indexed": total_succeeded,
            "failed": total_failed,
            "index_name": self.index_name,
            "audio_reports_processed": len(reports["audio"]),
            "video_reports_processed": len(reports["video"]),
            "audio_files_found": sum(1 for doc in all_documents if doc["contentType"] == "audio"),
            "video_files_found": sum(1 for doc in all_documents if doc["contentType"] == "video")
        }
        
        report_blob_name = f"scorm-output/multimedia_indexing_report_fixed_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
        report_client = self.container.get_blob_client(report_blob_name)
        report_client.upload_blob(json.dumps(report, indent=2), overwrite=True)
        
        logger.info(f"📊 Report saved to: {report_blob_name}")

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Index multimedia content to Azure AI Search')
    parser.add_argument('--index-name', type=str, default="suncor-scorm-content",
                       help='Name of the search index')
    parser.add_argument('--verbose', action='store_true',
                       help='Enable verbose logging')
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    try:
        indexer = MultimediaIndexerFixed(index_name=args.index_name)
        indexer.index_multimedia_content()
        
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise

if __name__ == "__main__":
    main()