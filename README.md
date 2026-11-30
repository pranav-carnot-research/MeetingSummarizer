# Meeting Summarizer

FastAPI backend and React UI for transcription, speaker diarization, and meeting summaries. Whisper and Pyannote process audio locally. Summarization uses the configured provider (Gemini, Groq, or local Ollama); cloud providers receive transcript content.

## Pull both repositories

Run these from your existing backend checkout. Commit or stash any target-machine changes before pulling.

```bash
git fetch origin
git checkout feature/remove-tier-limits
git pull --ff-only origin feature/remove-tier-limits
```

The frontend is a separate repository, ignored by the backend repository. For a new frontend checkout:

```bash
git clone --branch testing_meeting_sumamriser https://github.com/pavan-carnot/meeting-summariser-ui.git meeting-summariser-ui
```

If the frontend directory already exists:

```bash
git -C meeting-summariser-ui fetch origin
git -C meeting-summariser-ui checkout testing_meeting_sumamriser
git -C meeting-summariser-ui pull --ff-only origin testing_meeting_sumamriser
```

## Python environment

Use Python 3.11+ and install FFmpeg plus the system audio libraries. On Ubuntu:

```bash
sudo apt-get update
sudo apt-get install -y ffmpeg libsndfile1 libportaudio2 python3-venv build-essential
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
```

Install a matching torch/torchaudio/torchvision set appropriate for the target's hardware first, then:

```bash
python -m pip install -r requirements.txt
python -m pip check
python -c 'import torch; print(torch.__version__); print("CUDA available:", torch.cuda.is_available())'
```

For Jetson Thor, use NVIDIA's compatible JetPack/PyTorch environment; do not use the repository's generic CUDA Docker setup as a Jetson installation recipe. This repository does not yet lock a tested Thor dependency set. A successful dependency check does not verify model inference or binary compatibility.

## Configuration

If `.env` does not exist, copy `.env.example` to `.env`. Set your own Gemini API key and an available model, or select another provider. Never commit credentials. For Ollama, run the local service and pull `mistral` first. Keep the Hugging Face token available for gated model downloads and accept the applicable model terms.

Model files under `models/` are required for diarization. The pipeline configuration also references a Hugging Face embedding model. Whisper, embedding, and NLI weights may download on first use. Run from the repository root so relative paths resolve.

## Build and run on Thor

Install Node.js/npm, then build the frontend for same-origin API access:

```bash
cd meeting-summariser-ui
npm ci
VITE_API_URL= npm run build
cd ..
source venv/bin/activate
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1
```

Open `http://<thor-host>:8000`. Check `http://<thor-host>:8000/api/health`. Start with a short audio upload to verify transcription, diarization, and summarization on the actual hardware. The health endpoint only checks the web server. Browser microphone recording requires HTTPS or localhost; SSH port forwarding to localhost is suitable for remote development.

One worker avoids duplicating large model instances and splitting in-memory recording state. Tier limits are intentionally disabled on these testing branches. The service has no authentication; use a trusted network or SSH tunnel.

For frontend development, keep the backend running and use `VITE_API_URL= npm run dev` in the frontend directory, then open localhost:5173.

`app.py` is an alternative Streamlit interface with additional dependencies, not the entry point above. Existing Docker files target a generic NVIDIA server and have not been validated on Thor.

## Repository contents

`main.py`, `config.py`, `core/`, `services/`, `models/`, `static/`, and `templates/` support the backend. `recordings/` and `job_results/` contain runtime data. Reports, presentations, benchmarks, demo assets, and experimental scripts are not needed to start the application. Keep recordings and credentials out of new commits.
