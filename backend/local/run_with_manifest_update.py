import os
import sys
import subprocess
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def run_processor_with_update(processor_script: str, args: list):
    """Run a processor script and then update master manifest"""
    
    # Get the directory of the processor script
    script_path = Path(processor_script)
    script_dir = script_path.parent
    
    # Run the processor script
    logger.info(f"Running processor: {processor_script} {' '.join(args)}")
    
    cmd = [sys.executable, processor_script] + args
    result = subprocess.run(cmd, cwd=script_dir)
    
    if result.returncode != 0:
        logger.error(f"Processor failed with return code: {result.returncode}")
        return result.returncode
    
    logger.info("Processor completed successfully")
    
    # Update master manifest
    logger.info("Updating master manifest...")
    
    update_script = Path(__file__).parent / "update_master_manifest.py"
    update_cmd = [sys.executable, str(update_script)]
    update_result = subprocess.run(update_cmd)
    
    if update_result.returncode != 0:
        logger.error(f"Master manifest update failed with return code: {update_result.returncode}")
        return update_result.returncode
    
    logger.info("Master manifest updated successfully")
    return 0


def main():
    """Main entry point"""
    if len(sys.argv) < 2:
        print("Usage: python run_with_manifest_update.py <processor_script> [args...]")
        print("\nExamples:")
        print("  python run_with_manifest_update.py 2_text-processor/text_files_extractor.py --all")
        print("  python run_with_manifest_update.py 3_pdf-processor/azure_ai_doc_intel.py --prefix scorm-output/package1")
        print("  python run_with_manifest_update.py 6_video-processor/azure_vid_indexer.py --all --batch 5")
        sys.exit(1)
    
    processor_script = sys.argv[1]
    args = sys.argv[2:]
    
    exit_code = run_processor_with_update(processor_script, args)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()