import os
from dotenv import load_dotenv
load_dotenv()

# If access_token.json sits next to this script
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
BASE_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
BUCKET_NAME = os.getenv("BUCKET_NAME")


from fastapi import FastAPI, File, UploadFile, HTTPException, Query, Request, Form
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import shutil
import pandas as pd
import xml.etree.ElementTree as ET
import json
from google.cloud import storage

# import logging
# logging.basicConfig(level=logging.DEBUG)
from agent_session_run import main_session

app = FastAPI()
UPLOAD_FOLDER = "uploads"  # Directory to save uploaded files and read from

# Mount the 'front-end' folder to serve static files (CSS, JS, etc.)
app.mount("/static", StaticFiles(directory="front-end/static"), name="static")


def parse_xml(file_path):
    def parse_element(element):
        data = {**element.attrib}
        if element.text and element.text.strip():
            data['text'] = element.text.strip()
        for child in element:
            data[child.tag] = parse_element(child)
        return data

    try:
        tree = ET.parse(file_path)
        root = tree.getroot()
        rows = [parse_element(child) for child in root]
        df = pd.json_normalize(rows)
        return df
    except Exception as e:
        print(f"XML parsing error: {e}")
        return None


def read_dat_file(file_path, encoding="utf-8"):
    try:
        df = pd.read_csv(file_path, sep=r'\s+|,|\t', engine='python', encoding=encoding, on_bad_lines="skip")
        return df if not df.empty else None
    except Exception as e:
        print(f"DAT file error: {e}")
        return None


def convert_to_csv(input_path: str, encoding: str = "utf-8") -> str:
    ext = input_path.split('.')[-1].lower()
    base, _ = os.path.splitext(input_path)  # unpack tuple
    output_path = base + ".csv"
    try:
        # Try utf-8 first, fallback to latin1 on error
        read_success = False
        df = None

        if ext == 'csv':
            try:
                df = pd.read_csv(input_path, encoding=encoding, engine='python', on_bad_lines='skip')
                read_success = True
            except UnicodeDecodeError:
                df = pd.read_csv(input_path, encoding="latin1", engine='python', on_bad_lines='skip')
                read_success = True
        elif ext in ['xls', 'xlsx']:
            df = pd.read_excel(input_path)
            read_success = True
        elif ext == 'json':
            try:
                with open(input_path, 'r', encoding=encoding) as f:
                    data = json.load(f)
            except UnicodeDecodeError:
                with open(input_path, 'r', encoding="latin1") as f:
                    data = json.load(f)
            df = pd.json_normalize(data)
            read_success = True
        elif ext == 'xml':
            df = parse_xml(input_path)  # ensure this function handles encoding internally
            read_success = True
        elif ext == 'dat':
            df = read_dat_file(input_path, encoding=encoding)  # adjust similarly for fallback
            read_success = True
        else:
            print("Unsupported file extension.")
            return None

        if df is not None and not df.empty and read_success:
            # Always write the output as UTF-8
            df.to_csv(output_path, index=False, encoding="utf-8")
            print(f"File converted and saved to {output_path} in UTF-8 format")
            return output_path
        else:
            print(f"No data found in {input_path}")
            return None
    except Exception as e:
        print(f"Conversion error: {e}")
        return None
    

def upload_to_gcs(local_file_path, bucket_name, destination_name):
    """Upload converted file to GCS and return public URL."""
    
    storage_client = storage.Client.from_service_account_json(GOOGLE_APPLICATION_CREDENTIALS)
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(destination_name)
    
    blob.upload_from_filename(local_file_path)

    # blob.make_public()
    
    # Return the public URL
    return None

# Route to serve the index.html at root "/"
@app.get("/", response_class=HTMLResponse)
async def read_index():
    index_path = os.path.join("front-end", "index.html")
    if os.path.isfile(index_path):
        with open(index_path, "r", encoding="utf-8") as f:
            return f.read()
    else:
        raise HTTPException(status_code=404, detail="Index page not found")
    
@app.post("/process/")
async def process_file(
    file: UploadFile = File(None),
    fbdi_validations_file_path: str = Form(""),
    file_details: str = Form(""),
    filename: str = Query(None, description="Use filename from uploads folder if no file uploaded")
):
    
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

    if file is not None:
        save_path = os.path.join(UPLOAD_FOLDER, file.filename)
        with open(save_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        input_path = save_path
    elif filename is not None:
        input_path = os.path.join(UPLOAD_FOLDER, filename)
        if not os.path.isfile(input_path):
            raise HTTPException(status_code=404, detail="File not found in uploads folder")
    else:
        raise HTTPException(status_code=400, detail="Either upload a file or provide filename query parameter")
    # print(f"Input_path: {input_path}")
    base_dir = BASE_DIRECTORY
    output_path = convert_to_csv(input_path)

    if output_path:
        full_output_path = os.path.join(base_dir, output_path)
        # print(f"full_output_path: {full_output_path}")
        # Upload to GCS
        gcs_url = upload_to_gcs(
            local_file_path=full_output_path,
            bucket_name=BUCKET_NAME, 
            destination_name=f"converted/{os.path.basename(full_output_path)}"
        )

        gcs_link = f"gs://{BUCKET_NAME}/converted/" + str(os.path.basename(full_output_path))
        legacy_file_path = gcs_link
        # print(f"gcs_url: {gcs_link}")
        print(f"\nfbdi validations file path: {fbdi_validations_file_path}")
        
        print(f"\nfile_details: {file_details}")
        
    try:
        result = await main_session(legacy_file_path, file_details, fbdi_validations_file_path)
    except Exception as e:
        error_msg = str(e)
        if "429" in error_msg or "RESOURCE_EXHAUSTED" in error_msg:
            raise HTTPException(
                status_code=429,
                detail="API rate limit exceeded after retries. Please try again later."
            )
        raise HTTPException(
            status_code=500,
            detail=f"Data transformation pipeline failed: {error_msg}"
        )

    if output_path is None or not os.path.isfile(output_path):
        raise HTTPException(status_code=400, detail="File conversion failed or unsupported file type")

    return {
        "gcs_url": gcs_link,
        "fbdi_validations_file_path": fbdi_validations_file_path,
        "file_details": file_details,
        "result": result
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("file_conversion:app", host="0.0.0.0", port=8000, reload=True)
