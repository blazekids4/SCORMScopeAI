import azure.functions as func
import azure.durable_functions as df
import logging
import json
import os
from datetime import datetime

app = df.DurableOrchestrationClient(func.FunctionApp())

# Blob trigger to start processing when new SCORM package arrives
@app.blob_trigger(
    arg_name="myblob",
    path="scorm-input/{name}",
    connection="BLOB_CONN_STR"
)
@app.durable_client_input(client_input_binding="starter")
async def blob_trigger_start(myblob: func.InputStream, starter: str):
    """Triggers when a new SCORM ZIP is uploaded to the input container"""
    logging.info(f"Processing new SCORM package: {myblob.name}")
    
    # Extract package info from blob
    blob_name = myblob.name
    package_id = os.path.splitext(os.path.basename(blob_name))[0]
    
    # Start the orchestration
    client = df.DurableOrchestrationClient(starter)
    instance_id = await client.start_new(
        orchestration_function_name="scorm_orchestrator",
        instance_id=f"scorm-{package_id}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        client_input={
            "blob_name": blob_name,
            "package_id": package_id,
            "container": "scorm-input"
        }
    )
    
    logging.info(f"Started orchestration with ID = {instance_id}")
    return {"instance_id": instance_id, "package_id": package_id}

# HTTP trigger for manual processing
@app.route(route="process_scorm", methods=["POST"])
@app.durable_client_input(client_input_binding="starter")
async def http_trigger_start(req: func.HttpRequest, starter: str) -> func.HttpResponse:
    """HTTP endpoint to manually trigger SCORM processing"""
    try:
        req_body = req.get_json()
        package_id = req_body.get('package_id')
        blob_name = req_body.get('blob_name')
        
        if not package_id or not blob_name:
            return func.HttpResponse(
                "Please provide package_id and blob_name in request body",
                status_code=400
            )
        
        client = df.DurableOrchestrationClient(starter)
        instance_id = await client.start_new(
            orchestration_function_name="scorm_orchestrator",
            instance_id=f"scorm-{package_id}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            client_input={
                "blob_name": blob_name,
                "package_id": package_id,
                "container": "scorm-input"
            }
        )
        
        return func.HttpResponse(
            json.dumps({"instance_id": instance_id, "package_id": package_id}),
            status_code=200,
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"Error starting orchestration: {str(e)}")
        return func.HttpResponse(f"Error: {str(e)}", status_code=500)

# Status check endpoint
@app.route(route="status/{instance_id}")
@app.durable_client_input(client_input_binding="client")
async def get_status(req: func.HttpRequest, client: str) -> func.HttpResponse:
    """Check the status of an orchestration"""
    instance_id = req.route_params.get('instance_id')
    
    client = df.DurableOrchestrationClient(client)
    status = await client.get_status(instance_id)
    
    if status is None:
        return func.HttpResponse("Instance not found", status_code=404)
    
    return func.HttpResponse(
        json.dumps({
            "instanceId": status.instance_id,
            "runtimeStatus": status.runtime_status,
            "input": status.input,
            "output": status.output,
            "createdTime": status.created_time.isoformat() if status.created_time else None,
            "lastUpdatedTime": status.last_updated_time.isoformat() if status.last_updated_time else None
        }),
        mimetype="application/json"
    )