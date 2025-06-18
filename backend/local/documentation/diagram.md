# SCORM to LLM Pipeline

A simple end-to-end diagram showing how five SCORM ZIPs flow through extraction, processing, and indexing:

```markdown
            ┌──────────────────────────┐
            │ 1. Upload 5 SCORM ZIPs   │
            │    to Azure Blob “input” │
            └─────────────┬────────────┘
                          │ Blob‐Created Event
                          ▼
            ┌──────────────────────────┐
            │ 2. Durable Orchestrator  │
            │    (Unzip & Classify)    │
            └─────────────┬────────────┘
                          │ Enqueue per‐file
                          ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ Text Processor  │    │ PDF Processor   │    │ Image Processor │    │ Video Processor │
│ (HTML / XML)    │    │ (Doc Intelli.)  │    │(Computer Vision)│    │ (Video Indexer) │
└───────┬─────────┘    └───────┬─────────┘    └───────┬─────────┘    └───────┬─────────┘
        │                      │                      │                      │
        ▼                      ▼                      ▼                      ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 3. Normalize & write JSON to “scorm-output” Blob (one blob per file) │
└─────────────────────────────────────────────────────────────────────────┘
                          │
                          ▼
            ┌──────────────────────────┐
            │ 4. Indexer Function      │
            │    • Read new JSON blobs │
            │    • Chunk & embed       │
            │    • Push into Search    │
            └─────────────┬────────────┘
                          │
                          ▼
            ┌──────────────────────────┐
            │ 5. Azure Cognitive Search│
            │    • Vector + semantic   │
            │      index of all chunks │
            └──────────────────────────┘
```