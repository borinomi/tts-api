{
"command": {
"text": "더빙할 내용은",
"speed": 0,
"pitch": 0,
"endPitch": 0,
"endDuration": 0,
"volume": 0,
"effectMode": "NORMAL"
},
"voiceFontSeq": "42819904",
"savePath": "/workspace/tts",
"fileName": "output"
}



{

&nbsp; "variables": {

&nbsp;   "projectId": "gen-lang-client-0163500798",

&nbsp;   "locationId": "global",

&nbsp;   "synthesizeOptions": {

&nbsp;     "text": "{{ $json.text }}",

&nbsp;     "languageCode": "ko-KR",

&nbsp;     "encodingType": "LINEAR16",

&nbsp;     "speakingRate": 1,

&nbsp;     "sampleRateHertz": "44100",

&nbsp;     "volumeGainDb": 0,

&nbsp;     "chirp3Name": "ko-KR-Chirp3-HD-{{ $json.voice }}"

&nbsp;   }

&nbsp; },

&nbsp; "savePath": "/home/node/.n8n-files/tts",

&nbsp; "fileName": "test\_tts"

}



