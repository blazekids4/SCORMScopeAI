import os
import json
import xml.etree.ElementTree as ET
from openai import AzureOpenAI
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

client = AzureOpenAI(
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("AZURE_OPENAI_API_KEY"),
    api_version="2024-02-01"
)

def strip_ns(tag):
    if '}' in tag:
        return tag.split('}', 1)[1]
    return tag

def elem_to_dict(elem):
    node = {}
    for k, v in elem.attrib.items():
        node[k] = v
    text = (elem.text or '').strip()
    if text:
        node['__text'] = text
    for child in elem:
        tag = strip_ns(child.tag)
        node.setdefault(tag, []).append(elem_to_dict(child))
    return node

def xml_to_json(xml_path):
    tree = ET.parse(xml_path)
    root = tree.getroot()
    return { strip_ns(root.tag): elem_to_dict(root) }

def write_json(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def extract_metadata_with_openai(manifest_json):
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME", "gpt-4o")
    system_prompt = (
        "You are an assistant that extracts high-value HR metadata "
        "from a SCORM manifest JSON. Return ONLY a valid flat JSON object with keys like "
        "courseId, title, description, language, keywords, topics, etc. Do not include any explanation or markdown."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user",   "content": json.dumps(manifest_json)}
    ]
    resp = client.chat.completions.create(
        model=deployment,
        messages=messages,
        temperature=0
    )
    content = resp.choices[0].message.content.strip()
    # Debug: print the raw content
    print("RAW LLM RESPONSE:\n", content)
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        print("Failed to decode JSON from LLM response.")
        raise e

def main():
    base = os.path.dirname(os.path.abspath(__file__))
    xml_path = os.path.join(base, 'imsmanifest.xml')
    json_path = os.path.join(base, 'imsmanifest.json')
    enriched_path = os.path.join(base, 'imsmanifest_enriched.json')

    # 1. Parse XML → JSON
    manifest = xml_to_json(xml_path)
    write_json(json_path, manifest)
    print(f'Wrote raw JSON to {json_path}')

    # 2. Call Azure OpenAI to extract metadata
    metadata = extract_metadata_with_openai(manifest)

    # 3. Merge and write enriched JSON
    enriched = { **manifest, **metadata }
    write_json(enriched_path, enriched)
    print(f'Wrote enriched JSON to {enriched_path}')

if __name__ == '__main__':
    main()