# Gren Wall Studio

Windows desktop app for managing contacts and handling Telugu voice interactions. The source build starts with an empty contact list and uses a separate browser storage key. Open `Gren-Wall.html` in Edge to inspect the interface. Contact imports stay in local browser storage.

## Desktop setup

Use Windows with Python 3.12 and Microsoft Edge. The installed app uses Phone Link and VB-CABLE for call audio. Configure them separately before enabling live calls.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe gren_intent.py
.\.venv\Scripts\python.exe te_time_training.py
.\.venv\Scripts\python.exe te_response.py
.\.venv\Scripts\python.exe te_topics.py
```

The dependency versions reflect the Windows installation. The four scripts build local language resources from the included Python modules.

For the voice engine, supply the Telugu ASR model and tokens in `teasr/` and the relevant voice model directories (`bhava_full/` or `tts/`, and `spanda/` for the alternate voice). Install Magnitude CLI and make the Qwen model selected by `magnitude-model.txt` available locally. Personal voice conversion requires separate assets in `voice-converter/`.

Start the local bridge and Edge interface with `.\.venv\Scripts\python.exe cable_studio.py`. The bridge listens on localhost port 47845. Use a consenting test contact when testing live audio.

This repository excludes contact records, exports, audio samples, voice profiles, model binaries, credentials and runtime logs. The bundled SheetJS code in the HTML retains its copyright notice. Its license is in `SheetJS-LICENSE.txt`.
