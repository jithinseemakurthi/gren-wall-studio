<div align="center">

# Gren Wall Studio

**Manage leads, schedule callbacks, and handle Telugu voice conversations from a Windows desktop.**

[Quick start](#quick-start) · [Screenshots](#screenshots) · [Desktop installation](#desktop-installation) · [Troubleshooting](#troubleshooting)

</div>

![Gren Wall Studio in Edge with lead counts, Quick call controls, and Telugu business notes](docs/screenshots/workspace.png)

Gren Wall Studio keeps your call list and follow-up notes in one workspace. Filter leads by status, record the next callback in Indian Standard Time (IST), and export your work to Excel. The optional desktop engine adds PDF extraction, Telugu speech recognition, and spoken replies using local models.

| What you want to do | What you need |
| --- | --- |
| Manage leads, import spreadsheets, or export a backup | [Open the HTML app](#quick-start) in Microsoft Edge |
| Extract leads from PDFs or use Telugu voice features | [Install the Windows desktop engine](#desktop-installation) |
| Route a live call through the assistant | Desktop engine, a paired phone in Phone Link, and VB-CABLE |

## Quick start

[Download the source ZIP](https://github.com/jithinseemakurthi/gren-wall-studio/archive/refs/heads/main.zip), extract it, and open **Gren-Wall.html** in Microsoft Edge. With Git installed, you can also use PowerShell.

```powershell
git clone https://github.com/jithinseemakurthi/gren-wall-studio.git
cd gren-wall-studio
Start-Process .\Gren-Wall.html
```

1. Choose **Add lead** to enter a company and an Indian mobile number, or choose **Template** to download a blank Excel workbook.
2. Use **Upload leads** to import an XLSX, XLS, or CSV file up to 10 MB. Check the column mapping and duplicates before saving.
3. Set the status to **Callback**, choose a date and time, and save. Open **Callbacks** in the sidebar to review upcoming calls.

The workspace starts empty. When you open the HTML file directly, the voice panel may show **Connecting**. The contact list and spreadsheet tools work without Python.

> [!IMPORTANT]
> Leads are saved in the current browser profile on this device. Use **Export all** before clearing browser data, moving the HTML file, or switching computers. Keep exported spreadsheets outside the repository.

## Screenshots

| Import a list | Schedule a callback |
| :--- | :--- |
| ![Upload leads dialog with a file drop area and Excel template link](docs/screenshots/upload.png) | ![Add lead form showing the Callback status and IST date and time fields](docs/screenshots/callback.png) |
| Choose a spreadsheet or download the template. PDF extraction requires the desktop engine. | Save the requested service, callback time, and notes together. |

## Desktop installation

Use **Windows**, **Microsoft Edge**, **Python 3.12**, and **PowerShell**. Run the commands below from the project folder. The first setup needs internet access for packages and model downloads.

### 1. Install dependencies

The [uv](https://docs.astral.sh/uv/) commands below create an isolated Python environment and check the installed packages.

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
uv pip check --python .venv\Scripts\python.exe
```

<details>
<summary>Use Python and pip instead</summary>

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

</details>

### 2. Build the Telugu language files

Run these scripts once to build the local classifiers and callback-time data from examples in the source tree.

```powershell
.\.venv\Scripts\python.exe gren_intent.py
.\.venv\Scripts\python.exe te_time_training.py
.\.venv\Scripts\python.exe te_response.py
.\.venv\Scripts\python.exe te_topics.py
```

Check for `gren_intent.npz`, `te_time.json`, `te_response.json`, and `te_topics.npz` in the project folder.

### 3. Download the speech models

Studio prepares **both** voice styles at startup. Download all three model folders into the project root. Review the terms on each model page before use.

| Component | Model | Local folder |
| --- | --- | --- |
| Telugu speech recognition | [IndicConformer INT8 for sherpa-onnx](https://huggingface.co/csndhanasekar/sherpa-onnx-indicconformer-te-int8) | `teasr/` |
| Warm voice | [Vachik Bhava Indic 82M Full](https://huggingface.co/viswamaicoe/vachik-bhava-indic-82M-full) | `bhava_full/` |
| Quick voice | [Vachik Spanda Telugu 5M](https://huggingface.co/viswamaicoe/vachik-spanda-telugu-callcentre-5M) | `spanda/` |

These commands use the Hugging Face CLI installed with the Python dependencies. The pinned revisions match the speech model weights used in the Windows installation.

```powershell
$hf = ".\.venv\Scripts\hf.exe"
& $hf download csndhanasekar/sherpa-onnx-indicconformer-te-int8 --revision 638940e6fe0302e50042e865a26d5e45579ebce5 --local-dir teasr
& $hf download viswamaicoe/vachik-bhava-indic-82M-full --revision 9881f3b3981463478b057d7a26aeec4f27d2ef9a --local-dir bhava_full
& $hf download viswamaicoe/vachik-spanda-telugu-callcentre-5M --revision 36dd5a9ebc273f6d62b21b8d4699e1772bb8af16 --local-dir spanda
```

### 4. Prepare Qwen and launch Studio

Install **Magnitude CLI** for Windows. The default [model selection](magnitude-model.txt) uses [Qwen3.5 2B, Q6_K](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF). These commands assume the default installation path.

```powershell
$mag = "$env:LOCALAPPDATA\Programs\Magnitude CLI\magnitude.exe"
& $mag models pull "unsloth/Qwen3.5-2B-GGUF:Q6_K"
& $mag models list
.\.venv\Scripts\python.exe cable_studio.py
```

Keep PowerShell open and use the Edge window that Studio launches. Wait for the voice engine to finish preparing, then choose **Talk to Qwen** to test a conversation before making a call.

### 5. Connect a phone for live calls (optional)

Pair a phone with **Microsoft Phone Link** and confirm that calling works from Windows. Install [VB-CABLE](https://vb-audio.com/Cable/) and check the recording and playback devices before enabling **Use VB-CABLE for live calls**.

> [!WARNING]
> Get consent before using the assistant on a call. VB-CABLE can change the Windows microphone for up to three minutes. Other apps using the microphone may hear the assistant. Check your input device after testing.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Voice controls stay disabled | Start `cable_studio.py` and use the Edge window it opens. The local bridge uses `127.0.0.1:47845`. |
| Qwen does not start | Check `magnitude models list` and confirm that the local Magnitude service can use port `10100`. |
| Speech initialization fails | Check `teasr/model.int8.onnx`, `teasr/tokens.txt`, and both voice folders. Review `studio-errors.log` locally. |
| PDF upload asks you to wait | Wait for the desktop bridge to connect. For browser-only use, choose Excel or CSV. |
| Greeting preview or personal voice is unavailable | The source release excludes recorded samples and personal profiles. Personal voice conversion requires additional assets in `voice-converter/`. |

## Source guide

- [Gren-Wall.html](Gren-Wall.html) contains the interface, browser storage, and spreadsheet tools.
- [cable_studio.py](cable_studio.py) starts the desktop app. [lead_link.py](lead_link.py) handles the local connection.
- [magnitude_local.py](magnitude_local.py) connects to Qwen. [te_speech.py](te_speech.py) manages voice generation.
- [pdf_local.py](pdf_local.py) handles PDF extraction. [cable_route.py](cable_route.py) manages audio routing.

The repository excludes contact lists, recordings, model weights, credentials, and runtime logs. The bundled SheetJS code retains its [Apache 2.0 license](SheetJS-LICENSE.txt).
