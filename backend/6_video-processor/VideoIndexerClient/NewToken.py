import os
import requests
from azure.identity import AzureCliCredential, ClientSecretCredential
from dotenv import load_dotenv
import json
from datetime import datetime

load_dotenv()

# Get configuration
subscription_id = os.getenv("AZURE_SUBSCRIPTION_ID")
resource_group = os.getenv("VIDEO_INDEXER_RESOURCE_GROUP")
account_name = os.getenv("VIDEO_INDEXER_ACCOUNT_NAME")

print(f"Subscription ID: {subscription_id}")
print(f"Resource Group: {resource_group}")
print(f"Account Name: {account_name}")

if not all([subscription_id, resource_group, account_name]):
    print("\nERROR: Missing required environment variables!")
    print("Please set: VIDEO_INDEXER_RESOURCE_GROUP and VIDEO_INDEXER_ACCOUNT_NAME")
    exit(1)

# Get Azure credential
try:
    if os.getenv("AZURE_CLIENT_ID") and os.getenv("AZURE_CLIENT_SECRET"):
        credential = ClientSecretCredential(
            tenant_id=os.getenv("AZURE_TENANT_ID"),
            client_id=os.getenv("AZURE_CLIENT_ID"),
            client_secret=os.getenv("AZURE_CLIENT_SECRET")
        )
        print("\nUsing Service Principal authentication")
    else:
        credential = AzureCliCredential()
        print("\nUsing Azure CLI authentication")
    
    # Get ARM token
    print("\nGetting ARM access token...")
    arm_token = credential.get_token("https://management.azure.com/.default").token
    print("✓ Got ARM token")
    
    # Generate Video Indexer token
    url = f"https://management.azure.com/subscriptions/{subscription_id}/resourceGroups/{resource_group}/providers/Microsoft.VideoIndexer/accounts/{account_name}/generateAccessToken?api-version=2024-01-01"
    
    headers = {
        "Authorization": f"Bearer {arm_token}",
        "Content-Type": "application/json"
    }
    
    body = {
        "permissionType": "Contributor",
        "scope": "Account"
    }
    
    print(f"\nGenerating Video Indexer token...")
    response = requests.post(url, headers=headers, json=body)
    
    if response.status_code == 200:
        token = response.json()["accessToken"]
        print("\n✓ Successfully generated Video Indexer access token!")
        print("\nAdd this to your .env file:")
        print(f"VIDEO_INDEXER_ACCESS_TOKEN={token}")
        
        # Decode token to show expiration
        import jwt
        decoded = jwt.decode(token, options={"verify_signature": False})
        exp_timestamp = decoded.get('exp', 0)
        exp_time = datetime.fromtimestamp(exp_timestamp)
        print(f"\nToken expires at: {exp_time} UTC")
        print(f"Current time: {datetime.utcnow()} UTC")
        
    else:
        print(f"\n✗ Failed to generate token: {response.status_code}")
        print(f"Response: {response.text}")
        
except Exception as e:
    print(f"\n✗ Error: {e}")
    print("\nTroubleshooting:")
    print("1. Make sure you're logged in to Azure CLI: az login")
    print("2. Set the correct subscription: az account set --subscription <id>")
    print("3. Or use Service Principal authentication by setting:")
    print("   - AZURE_CLIENT_ID")
    print("   - AZURE_CLIENT_SECRET")
    print("   - AZURE_TENANT_ID")