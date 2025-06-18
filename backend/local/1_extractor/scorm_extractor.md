# SCORM Package Extractor for Azure Blob Storage

This utility extracts and processes SCORM (Sharable Content Object Reference Model) packages stored in Azure Blob Storage. It downloads ZIP files, extracts their contents, analyzes file types, and uploads the extracted files back to Azure Blob Storage with proper organization.

## Features

- **Parallel Processing**: Process multiple SCORM packages concurrently using configurable worker threads
- **Asynchronous Uploads**: Leverages async/await for efficient blob uploads
- **Batch Operations**: Uploads files in configurable batches to optimize performance
- **Memory Optimization**: Streams large files to reduce memory footprint
- **Comprehensive Logging**: Detailed progress tracking and error reporting
- **File Type Analysis**: Automatically categorizes files by type (text, image, audio, video, etc.)
- **Manifest Generation**: Creates JSON manifests documenting package contents

## Prerequisites

- Python 3.7+
- Azure Storage Account with Blob Storage
- Azure credentials configured (see Authentication section)
- Required Python packages (see Installation)

## Installation

1. Clone the repository:

```bash
git clone <repository-url>
cd suncor/backend/local/1_extractor
```

2. Create a virtual environment:

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

Required packages:

```txt
azure-storage-blob>=12.0.0
azure-storage-blob[aio]>=12.0.0
azure-identity>=1.0.0
aiofiles>=0.8.0
python-dotenv>=0.19.0
```

## Configuration

Create a `.env` file in the same directory as the script:

```env
# Azure Storage Configuration
BLOB_CONN_STR=DefaultEndpointsProtocol=https;AccountName=<your-account>;AccountKey=<your-key>;EndpointSuffix=core.windows.net
INPUT_CONTAINER=your-container-name

# Processing Configuration
OUTPUT_PREFIX=scorm-output     # Prefix for output folders (default: scorm-output)
MAX_WORKERS=4                  # Number of parallel workers (default: 4)
BATCH_SIZE=10                  # Files per upload batch (default: 10)
```

## Authentication

The script supports multiple Azure authentication methods:

1. **Connection String** (configured in .env):

   - Easiest for development
   - Set `BLOB_CONN_STR` in your .env file

2. **DefaultAzureCredential** (for production):
   - Supports managed identities
   - Falls back to Azure CLI, environment variables, etc.
   - Remove connection string to use this method

## Usage

### Basic Usage

Run the script to process all SCORM packages:

```bash
python scorm_extractor.py
```

### Input Structure

Place your SCORM packages (ZIP files) in the Azure Blob container under the `scorm-input/` prefix:

```
your-container/
├── scorm-input/
│   ├── course1.zip
│   ├── course2.zip
│   └── course3.zip
```

### Output Structure

The script creates the following structure in your blob container:

```
your-container/
├── scorm-output/
│   ├── course1/
│   │   ├── course1_manifest.json
│   │   ├── index.html
│   │   ├── assets/
│   │   └── ...
│   ├── course2/
│   │   ├── course2_manifest.json
│   │   └── ...
```

### Manifest File Format

Each package gets a manifest file with metadata:

```json
{
  "packageId": "course1",
  "files": [
    {
      "path": "index.html",
      "extension": "html",
      "category": "text",
      "size": 15234
    },
    {
      "path": "assets/style.css",
      "extension": "css",
      "category": "text",
      "size": 8421
    }
  ]
}
```

## Performance Tuning

### Worker Configuration

Adjust `MAX_WORKERS` based on your system and network:

- **CPU-bound tasks**: Set to number of CPU cores
- **I/O-bound tasks**: Can be higher (2-4x CPU cores)
- **Azure limits**: Consider storage account throttling limits

### Batch Size

Adjust `BATCH_SIZE` for upload performance:

- **Larger batches** (20-50): Better for many small files
- **Smaller batches** (5-10): Better for large files or limited memory

### Memory Management

For very large packages or limited memory:

- Use `prepare_packages_batch()` instead of `prepare_packages_parallel()`
- Reduce `MAX_WORKERS`
- Decrease `BATCH_SIZE`

## File Type Mapping

The script categorizes files into:

| Category | Extensions                    |
| -------- | ----------------------------- |
| text     | html, js, css, xml, json, txt |
| pdf      | pdf                           |
| image    | png, jpg, gif                 |
| audio    | mp3, wav                      |
| video    | mp4, mov                      |
| other    | (all others)                  |

## Error Handling

- **Failed downloads**: Logged and skipped
- **Extraction errors**: Package marked as failed
- **Upload failures**: Individual file failures logged, processing continues
- **Permission errors**: Logged with file path

## Logging

The script provides detailed logging:

- Package processing start/completion
- Download progress
- Extraction status
- Upload progress
- Error details
- Final summary statistics

## Troubleshooting

### Common Issues

1. **Authentication Errors**

   - Verify connection string format
   - Check Azure credentials
   - Ensure storage account access

2. **Memory Issues**

   - Reduce `MAX_WORKERS`
   - Use batch processing mode
   - Process smaller packages

3. **Slow Performance**
   - Increase `MAX_WORKERS` for more parallelism
   - Adjust `BATCH_SIZE`
   - Check network connectivity
   - Monitor Azure Storage throttling

### Debug Mode

Enable debug logging:

```python
logging.basicConfig(level=logging.DEBUG)
```

## Azure Considerations

- **Storage Costs**: Monitor blob storage usage and transactions
- **Throttling**: Azure Storage has request limits; adjust workers if hitting limits
- **Network**: Use Azure VM in same region as storage for best performance
- **Security**: Use managed identities in production instead of connection strings

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

[Your License Here]

## Support

For issues or questions:

- Check the troubleshooting section
- Review Azure Storage documentation
- Submit an issue on GitHub
