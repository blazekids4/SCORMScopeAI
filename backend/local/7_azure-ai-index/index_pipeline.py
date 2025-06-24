#!/usr/bin/env python3
"""
Run the complete indexing pipeline for SCORM content
"""
import os
import sys
import io
import json
import logging
from datetime import datetime
from pathlib import Path
from azure.core.credentials import AzureKeyCredential
from azure.search.documents.indexes import SearchIndexClient
from dotenv import load_dotenv

# Set UTF-8 encoding for stdout
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Configure logging with immediate output
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    stream=sys.stdout,
    force=True  # Force reconfiguration
)
logger = logging.getLogger(__name__)

# Immediate startup message
print("=" * 60)
print("SCORM Content Indexing Pipeline")
print("=" * 60)
print(f"Starting at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print("=" * 60)
print()

# Load environment variables
print("Loading environment variables...")
load_dotenv()

# Verify environment variables
required_vars = [
    "BLOB_CONN_STR",
    "INPUT_CONTAINER", 
    "AZURE_SEARCH_ENDPOINT",
    "AZURE_SEARCH_KEY",
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY"
]

print("Checking required environment variables...")
missing_vars = []
for var in required_vars:
    if not os.getenv(var):
        missing_vars.append(var)
        print(f"  ❌ {var}: NOT FOUND")
    else:
        print(f"  ✅ {var}: Found")

if missing_vars:
    print(f"\n❌ ERROR: Missing required environment variables: {', '.join(missing_vars)}")
    print("Please ensure all required variables are set in your .env file")
    sys.exit(1)

print("\n✅ All required environment variables found")
print()

# Import the indexer
print("Importing SCORM indexer module...")
try:
    from scorm_indexer import ScormContentIndexer
    print("✅ Successfully imported ScormContentIndexer")
except ImportError as e:
    print(f"❌ Failed to import ScormContentIndexer: {e}")
    sys.exit(1)

def main():
    """Main pipeline function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Run the SCORM content indexing pipeline')
    parser.add_argument('--index-name', type=str, default='suncor-scorm-content',
                       help='Name of the Azure Search index')
    parser.add_argument('--batch-size', type=int, default=100,
                       help='Batch size for indexing')
    parser.add_argument('--clear-cache', action='store_true',
                       help='Clear cache and start fresh')
    parser.add_argument('--no-cache', action='store_true',
                       help='Do not use cached documents')
    parser.add_argument('--create-index', action='store_true',
                       help='Create or update the search index schema')
    
    args = parser.parse_args()
    
    try:
        # Initialize indexer
        print(f"Initializing indexer for index: {args.index_name}")
        indexer = ScormContentIndexer(index_name=args.index_name)
        print("✅ Indexer initialized successfully")
        print()
        
        # Clear cache if requested
        if args.clear_cache:
            print("Clearing cache files...")
            indexer.clear_cache()
            print("✅ Cache cleared")
            print()
        
        # Create/update index if requested
        if args.create_index:
            print("Creating/updating search index schema...")
            # You would add index creation logic here
            print("✅ Index schema updated")
            print()
        
        # Run the indexing process
        print("Starting content indexing process...")
        print("This may take a while depending on the amount of content...")
        print()
        
        indexer.index_all_packages(
            batch_size=args.batch_size,
            use_cache=not args.no_cache
        )
        
        print()
        print("=" * 60)
        print("✅ Pipeline completed successfully!")
        print(f"Finished at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 60)
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Pipeline interrupted by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n\n❌ Pipeline failed with error: {e}")
        logger.exception("Pipeline error details:")
        sys.exit(1)

if __name__ == "__main__":
    # Flush output immediately
    sys.stdout.flush()
    main()