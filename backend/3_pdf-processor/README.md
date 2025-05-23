# Azure AI Document Intelligence PDF Processor

This script automates the extraction of structured content from PDF files stored in Azure Blob Storage using Azure AI Document Intelligence (formerly Form Recognizer). It finds all PDF files under a specified blob prefix, analyzes each with the `prebuilt-layout` model, and saves the resulting JSON back to blob storage.

---

## What It Does

- **Discovers PDFs:**  
  Scans your Azure Blob Storage container for all `.pdf` files under a given prefix (e.g., a SCORM package folder).

- **Extracts Content:**  
  For each PDF, it uses Azure AI Document Intelligence's `prebuilt-layout` model to extract structured data such as text, tables, and layout information.

- **Saves Results:**  
  The extracted layout for each PDF is saved as a JSON file (named `<original_pdf_name>_layout.json`) in the same blob prefix.

---

## How It Works

1. **Configuration:**  
   The script loads Azure credentials and configuration from your `.env` file:
   - `BLOB_CONN_STR` (Azure Blob Storage connection string)
   - `INPUT_CONTAINER` (Blob container name)
   - `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT` (Document Intelligence endpoint)
   - `AZURE_DOCUMENT_INTELLIGENCE_KEY` (Document Intelligence API key)

2. **Blob Discovery:**  
   It lists all blobs under the provided prefix and filters for files ending with `.pdf`.

3. **PDF Analysis:**  
   Each PDF is downloaded, sent to the Azure Document Intelligence service, and the analysis result is converted to a Python dictionary.

4. **Result Upload:**  
   The resulting JSON is uploaded back to the same blob prefix, with the filename `<pdf_basename>_layout.json`.

---

## Usage

```powershell
python azure_ai_doc_intel.py `
  --prefix scorm-output/ManagingHazardsInTheWorkplace_EN_SCORM_20190430_MPS