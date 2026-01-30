import os
import socket
import json
import base64
from datetime import datetime
from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn
from playwright.async_api import async_playwright

app = FastAPI()

CDP_PORT = 9222
CDP_HOST = os.getenv("CDP_HOST", socket.gethostbyname("host.docker.internal"))

class FetchRequest(BaseModel):
    command: dict
    voiceFontSeq: str
    savePath: str
    fileName: str

def dict_to_formdata(data: dict) -> str:
    from urllib.parse import urlencode
    return urlencode(data)

async def execute_fetch(command: dict, voiceFontSeq: str, url: str, endpoint_name: str):
    print("=" * 50)
    print(f"[{endpoint_name}] Target URL: {url}")
    print(f"[{endpoint_name}] VoiceFontSeq: {voiceFontSeq}")
    print("=" * 50)

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(f"http://{CDP_HOST}:{CDP_PORT}")
        context = browser.contexts[0]
        page = context.pages[0] if context.pages else await context.new_page()

        form_body = dict_to_formdata(command)
        print(f"[{endpoint_name}] Form body: {form_body}")

        wrapped_command = f"""
        async (command) => {{
          const response = await fetch("{url}", {{
            headers: {{
              "accept": "application/json, text/plain, */*",
              "content-type": "application/x-www-form-urlencoded",
            }},
            referrer: "https://clovadubbing.naver.com/project/4727494",
            method: "POST",
            mode: "cors",
            credentials: "include",
            body: {json.dumps(form_body)}
          }});

          const blob = await response.blob();
          const arrayBuffer = await blob.arrayBuffer();
          return Array.from(new Uint8Array(arrayBuffer));
        }}
        """

        result_array = await page.evaluate(wrapped_command, command)
        text = bytes(result_array).decode('utf-8')
        mp3_data = base64.b64decode(text)

        print(f"[{endpoint_name}] 바이너리 크기: {len(mp3_data)} bytes")
        print(f"[{endpoint_name}] 헤더: {mp3_data[:3]}")
        print("=" * 50)

        return {
            'ok': True,
            'status': 200,
            'contentType': 'audio/mp3',
            'binary': mp3_data
        }

@app.post("/payload")
async def tistory_save(request: FetchRequest):
    try:
        url = f"https://clovadubbing.naver.com/api/v1/projects/voicefont/{request.voiceFontSeq}/preview/enc"

        result = await execute_fetch(
            command=request.command,
            voiceFontSeq=request.voiceFontSeq,
            url=url,
            endpoint_name="SAVE"
        )

        if result["ok"]:
            mp3_data = result["binary"]
            full_path = os.path.join(request.savePath, request.fileName + ".mp3")
            os.makedirs(request.savePath, exist_ok=True)

            with open(full_path, "wb") as f:
                f.write(mp3_data)

            return {
                "success": True,
                "status": result["status"],
                "contentType": result["contentType"],
                "base64": base64.b64encode(mp3_data).decode('utf-8'),
                "fileSize": len(mp3_data),
                "filePath": full_path,
                "fileName": request.fileName + ".mp3",
                "header": mp3_data[:3].hex(),
                "timestamp": datetime.now().isoformat()
            }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8019)