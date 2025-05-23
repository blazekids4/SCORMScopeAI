# Azure SCORM Image Description Extractor

This script processes all image files listed in a SCORM package manifest stored in Azure Blob Storage, generates detailed descriptions for each image using Azure OpenAI Vision (GPT-4o), and saves the results as a JSON file back to Azure Blob Storage.

## Features

- **Manifest Loading:** Loads a SCORM manifest from Azure Blob Storage.
- **Image Extraction:** Filters out and processes entries categorized as images.
- **Secure Access:** Generates a secure SAS URL for each image for temporary access.
- **Image Description:** Uses Azure OpenAI Vision to generate image descriptions.
- **Results Storage:** Saves the description results as a JSON file back to Azure Blob Storage.
- **Test Mode:** Allows processing a subset of images and prints results to the console for testing.

## Prerequisites

- Python 3.8 or higher.
- An Azure Blob Storage account and container with your SCORM package and manifest uploaded.
- An Azure OpenAI resource with GPT-4o or a compatible vision model deployed.
- A `.env` file located in the same directory as the script containing the following environment variables:

  ```
  BLOB_CONN_STR=your-azure-blob-connection-string
  INPUT_CONTAINER=your-container-name
  AZURE_OPENAI_ENDPOINT=https://your-openai-resource.openai.azure.com/
  AZURE_OPENAI_API_KEY=your-azure-openai-api-key
  AZURE_OPENAI_CHAT_DEPLOYMENT_NAME=gpt-4o
  ```

## Installation

1. **Clone the Repository or Copy the Script:**

   Clone this repository or copy the `azure_image_extract.py` file to your project.

2. **Install Dependencies:**

   Open the terminal in Visual Studio Code and run:

   ```sh
   pip install python-dotenv azure-storage-blob openai
   ```

3. **Configure Environment Variables:**

   In the same directory as the script, create a `.env` file and populate it with your Azure credentials and settings as shown in the Prerequisites section.

## Usage

### Process All Images and Save Results Back to Blob Storage

To process all images and upload the generated JSON file with image descriptions, run:

```sh
python azure_image_extract.py --prefix scorm-output/YourPackageId
```

Replace `scorm-output/YourPackageId` with the appropriate blob folder path containing your SCORM package and manifest.

### Test Mode

If you want to process only a subset of the images and print the descriptions to the console, use the `--test` option followed by the number of images to process:

```sh
python azure_image_extract.py --prefix scorm-output/YourPackageId --test 5
```

This command processes only the first 5 images from the manifest.

## How It Works

1. **Manifest Retrieval:**  
   The script loads the SCORM manifest file from Azure Blob Storage based on the provided prefix and extracts file entries.

2. **Image Filtering:**  
   It then filters the manifest for image entries based on a defined category.

3. **SAS URL Generation:**  
   A secure access signature (SAS) URL is generated for each image to allow temporary access for description processing.

4. **Image Description:**  
   The image is sent to Azure OpenAI Vision using a chat-based completion API. The detailed response is extracted and formatted.

5. **Results Upload:**  
   After processing, the descriptions are either uploaded back to Azure Blob Storage as a JSON file or printed to the console if in test mode.

## Troubleshooting

- **Environment Variables Missing:**  
  Ensure your `.env` file is correctly set up with all required Azure credentials and endpoints.

- **Azure Connection Issues:**  
  Verify that the Azure Blob Storage connection string and OpenAI API keys are valid and that your network allows outbound connections to the Azure endpoints.

- **Permission Errors:**  
  Check that your Azure Blob Storage container has the correct permissions for reading the manifest and writing the results.

## Additional Notes

- This script uses a secure SAS URL that expires after one hour. Adjust the expiry time in the code if you require a longer window.
- The image description functionality leverages the Azure OpenAI Vision endpoint. Ensure that the deployment name (`gpt-4o` by default) matches the one created in your Azure portal.
- For production use, consider adding enhanced error handling and logging.

Happy coding!
