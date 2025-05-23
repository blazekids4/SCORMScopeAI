# Azure AI Video Indexer

This repository contains a Python project that indexes and analyzes video files stored in Azure Blob Storage using Azure Video Indexer. The solution leverages a customized Video Indexer client (implemented in the `VidClient.py` module) and integrates with Azure Blob Storage for both input (video files and manifest) and output (analysis results).

---

## Table of Contents

- [Overview](#overview)
- [Prerequisites](#prerequisites)
- [Configuration](#configuration)
- [Environment Variables](#environment-variables)
- [Usage](#usage)
- [Workflow](#workflow)
- [Dependencies](#dependencies)
- [Azure Best Practices](#azure-best-practices)
- [Contributing](#contributing)
- [License](#license)

---

## Overview

The project performs the following:

- **Loads a manifest** from a specified Azure Blob Storage folder that lists video files.
- **Filters and extracts video entries** from the manifest based on extensions or video category.
- **Generates SAS URLs** for secure, temporary access to blobs.
- **Uploads videos** to Azure Video Indexer via their public URL.
- **Retrieves video indexing and analysis insights.**
- **Stores the insights** back into Azure Blob Storage as a JSON file.

The solution makes use of environment configurations to securely manage credentials and endpoints.

---

## Prerequisites

- **Python 3.8 or later**
- **Azure Blob Storage account** with an input container for video files.
- **Azure Video Indexer account** with appropriate permissions.
- **Azure CLI** or equivalent for setting up credentials.
- Installed Python packages (see [Dependencies](#dependencies)).

---

## Configuration

### Environment Variables

Create a `.env` file in the project root with the following content:

```dotenv
# Blob Storage configuration
BLOB_CONN_STR=<Your_Azure_Blob_Connection_String>
INPUT_CONTAINER=<Your_Input_Container_Name>

# Video Indexer configuration
VIDEO_INDEXER_API_ENDPOINT=https://api.videoindexer.ai
VIDEO_INDEXER_ACCOUNT_ID=<Your_Video_Indexer_Account_ID>
VIDEO_INDEXER_ACCESS_TOKEN=<Your_Video_Indexer_Access_Token>
VIDEO_INDEXER_SUBSCRIPTION_KEY=<Your_Video_Indexer_Subscription_Key>
VIDEO_INDEXER_LOCATION=eastus2

# Optional additional Video Indexer settings if required:
VI_ACCOUNT_NAME=<Your_VI_Account_Name>
VI_RESOURCE_GROUP=<Your_VI_Resource_Group>
VI_SUBSCRIPTION_KEY=<Your_VI_Subscription_Key>
```

> **Note:** Keep your credentials secure. For production, consider using Azure Key Vault or other secure credential management solutions.

---

## Usage

Run the main Azure Video Indexer script from the command line. For example:

```bash
python azure_vid_indexer.py --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS --test 3
```

**Arguments:**

- `--prefix`: Specifies the blob folder containing the manifest and video files.
- `--test`: If greater than 0, only the first N video files are processed (useful for testing). Omit or set to `0` to process all videos and upload results.

---

## Workflow

1. **Environment & Client Initialization:**

   - Load environment variables using the `dotenv` module.
   - Connect to Azure Blob Storage using the connection string from the `.env` file.
   - Initialize the `VideoIndexerClient` (from `VidClient.py`) which uses environment variables for configuration.

2. **Manifest Processing:**

   - The manifest JSON file is loaded from a specified Azure Blob Storage folder.
   - Video file entries are extracted based on file extensions (e.g., `.mp4`, `.mov`, etc.) or by category.

3. **Access Generation:**

   - For each video blob, a Shared Access Signature (SAS) URL is generated to enable Azure Video Indexer to access the video file.

4. **Video Processing:**

   - The video is uploaded to Azure Video Indexer via its SAS URL.
   - The script waits for the upload to complete and then retrieves video indexing insights.

5. **Results Storage:**

   - The indexing insights (or errors encountered) are stored as a JSON file back in the Azure Blob Storage container.

6. **Output:**
   - Results are printed to the console during test runs or uploaded to the blob container when processing the full set.

---

## Dependencies

- **[azure-storage-blob](https://pypi.org/project/azure-storage-blob/):** For interacting with Azure Blob Storage.
- **[python-dotenv](https://pypi.org/project/python-dotenv/):** For loading environment variables.
- **[requests](https://pypi.org/project/requests/):** For making HTTP requests to Azure Video Indexer.
- Standard libraries: `os`, `json`, `argparse`, `time`, `datetime`, and `pprint`.

Install the required packages with:

```bash
pip install azure-storage-blob python-dotenv requests
```

---

## Azure Best Practices

- **Security:** Always protect sensitive credentials using managed identities or Azure Key Vault.
- **Scalability:** Design your solution to handle a large number of video files by optimally managing API calls and asynchronous processing where appropriate.
- **Monitoring:** Implement logging and error monitoring to track video processing status and failures.
- **Azure Tools:** Consider using Azure SDKs and following the Azure Code Generation Best Practices for improved maintainability and consistency.

For more detailed guidance, refer to the official Azure [deployment best practices](https://learn.microsoft.com/en-us/azure/architecture/guide/) and Video Indexer documentation.

---

## Contributing

Contributions to this project are welcome. Please fork the repository and create a pull request. Ensure that you follow the coding standards and update the documentation if needed.

---

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for more details.
