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

class GotoRequest(BaseModel):
    url: str

@app.post("/goto")
async def goto_page(request: GotoRequest):
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(f"http://{CDP_HOST}:{CDP_PORT}")
            context = browser.contexts[0]
            page = context.pages[0] if context.pages else await context.new_page()

            await page.evaluate(f"window.location.href = {json.dumps(request.url)}")
            await page.wait_for_load_state("networkidle", timeout=60000)

            return {"success": True, "url": page.url}
    except Exception as e:
        return {"success": False, "error": str(e)}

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

class FetchRequest2(BaseModel):
    variables: dict  # synthesizeOptions, projectId 등
    savePath: str
    fileName: str

async def execute_fetch2(variables: dict, url: str, endpoint_name: str):
    print("=" * 50)
    print(f"[{endpoint_name}] Target URL: {url}")
    print(f"[{endpoint_name}] Variables: {json.dumps(variables, ensure_ascii=False)}")
    print("=" * 50)

    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp(f"http://{CDP_HOST}:{CDP_PORT}")
        context = browser.contexts[0]

        google_page = None
        for pg in context.pages:
            if "console.cloud.google.com" in pg.url:
                google_page = pg
                break

        if google_page is None:
            google_page = await context.new_page()
            print(f"[{endpoint_name}] Google Cloud Console 페이지로 이동 중...")
            await google_page.goto(
                "https://console.cloud.google.com/vertex-ai/studio/media/speech",
                wait_until="networkidle",
                timeout=60000
            )
            print(f"[{endpoint_name}] 페이지 로드 완료: {google_page.url}")
        else:
            print(f"[{endpoint_name}] 기존 Google 탭 사용: {google_page.url}")

        auth_headers = await google_page.evaluate("""
        async () => {
            function getCookie(name) {
                const match = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
                return match ? match[1] : null;
            }

            const sapisid = getCookie('SAPISID') || getCookie('__Secure-1PAPISID') || getCookie('__Secure-3PAPISID');
            if (!sapisid) {
                return { error: 'SAPISID cookie not found', cookies: document.cookie.substring(0, 200) };
            }

            const timestamp = Math.floor(Date.now() / 1000);
            const origin = 'https://console.cloud.google.com';
            const input = timestamp + ' ' + sapisid + ' ' + origin;

            const encoder = new TextEncoder();
            const data = encoder.encode(input);
            const hashBuffer = await crypto.subtle.digest('SHA-1', data);
            const hashArray = Array.from(new Uint8Array(hashBuffer));
            const hashHex = hashArray.map(b => b.toString(16).padStart(2, '0')).join('');

            const sapisidhash = timestamp + '_' + hashHex;

            return {
                authorization: 'SAPISIDHASH ' + sapisidhash
            };
        }
        """)

        print(f"[{endpoint_name}] 인증 헤더 생성 결과: {list(auth_headers.keys())}")

        if 'error' in auth_headers:
            print(f"[{endpoint_name}] 인증 에러: {auth_headers['error']}")
            return {
                'ok': False,
                'error': f"Auth header generation failed: {auth_headers['error']}"
            }

        body_payload = {
            "requestContext": {
                "clientVersion": "boq_cloud-boq-clientweb-vertexaistudio_20260202.09_p0",
                "pagePath": "/vertex-ai/studio/media/speech",
                "pageViewId": 3448201994227867,
                "trackingId": "d2109772875716787",
                "backendOverrides": {},
                "clientSessionId": "3652A8BC-B8F5-4CA9-9B58-A38D88815538",
                "projectId": variables.get("projectId", "gen-lang-client-0163500798"),
                "selectedPurview": {
                    "projectId": variables.get("projectId", "gen-lang-client-0163500798")
                },
                "jurisdiction": "global",
                "localizationData": {
                    "locale": "ko",
                    "timezone": "Asia/Tokyo"
                }
            },
            "querySignature": "2/uaQmRpLpIGZY7T60RYqu1JwvM12l2twDGEg2jNa9PS0=",
            "operationName": "SynthesizeSpeech",
            "variables": variables
        }

        body_json_str = json.dumps(body_payload, ensure_ascii=False)
        authorization = auth_headers['authorization']

        print(f"[{endpoint_name}] Authorization: {authorization[:30]}...")
        print(f"[{endpoint_name}] Body: {body_json_str[:200]}...")

        wrapped_command = f"""
        async () => {{
          const authHeader = {json.dumps(authorization)};
          const response = await fetch("{url}", {{
            headers: {{
              "accept": "*/*",
              "accept-language": "ko,en;q=0.9,en-US;q=0.8",
              "content-type": "application/json",
              "authorization": authHeader,
              "x-goog-authuser": "0"
            }},
            referrer: "https://console.cloud.google.com/",
            body: {json.dumps(body_json_str)},
            method: "POST",
            mode: "cors",
            credentials: "include"
          }});

          const text = await response.text();
          return JSON.stringify({{
            status: response.status,
            statusText: response.statusText,
            body: text
          }});
        }}
        """

        result_raw = await google_page.evaluate(wrapped_command)
        result_wrapper = json.loads(result_raw)

        print(f"[{endpoint_name}] HTTP Status: {result_wrapper['status']} {result_wrapper['statusText']}")
        print(f"[{endpoint_name}] 응답 길이: {len(result_wrapper['body'])} chars")
        print(f"[{endpoint_name}] 응답 미리보기: {result_wrapper['body'][:500]}")
        print("=" * 50)

        if result_wrapper['status'] != 200:
            return {
                'ok': False,
                'error': f"HTTP {result_wrapper['status']}: {result_wrapper['statusText']}",
                'raw': result_wrapper['body'][:2000]
            }

        result_json = json.loads(result_wrapper['body'])

        audio_b64 = None
        try:
            items = result_json if isinstance(result_json, list) else [result_json]
            for item in items:
                results = item.get("results", [item])
                for res in results:
                    data = res.get("data", {})
                    ui = data.get("ui", data)
                    synth = ui.get("synthesizeSpeech", None) if isinstance(ui, dict) else None
                    if synth:
                        audio_b64 = synth.get("audioContent") or synth.get("audioContentBytes")
                        if audio_b64:
                            break
                if audio_b64:
                    break
        except Exception as parse_err:
            print(f"[{endpoint_name}] 파싱 에러: {parse_err}")

        if not audio_b64:
            return {
                'ok': False,
                'error': 'audioContent not found in response',
                'raw': result_wrapper['body'][:2000]
            }

        return {
            'ok': True,
            'base64': audio_b64
        }


@app.post("/payload2")
async def google_tts_save(request: FetchRequest2):
    try:
        url = "https://cloudconsole-pa.clients6.google.com/v3/entityServices/AiplatformEntityService/schemas/AIPLATFORM_GRAPHQL:batchGraphql?key=AIzaSyCI-zsRP85UVOi0DjtiCwWBwQ1djDy741g&prettyPrint=false"

        result = await execute_fetch2(
            variables=request.variables,
            url=url,
            endpoint_name="GOOGLE_TTS"
        )

        if result["ok"]:
            return {
                "success": True,
                "base64": result["base64"],
                "timestamp": datetime.now().isoformat()
            }
        else:
            return {
                "success": False,
                "error": result.get("error", "Unknown error"),
                "raw": result.get("raw", "")[:1000]
            }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8019)