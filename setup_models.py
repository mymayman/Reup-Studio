"""Fetch public model files once. Do not send project data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from shutil import copyfileobj

from speech import MODELS, VOICE


def download(url, path):
    if path.is_file() and path.stat().st_size:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    print("Downloading", path.name, flush=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        stage = Path(folder) / "model"
        with urlopen(url, timeout=120) as response, stage.open("wb") as out:
            copyfileobj(response, out)
            expected = response.headers.get("Content-Length")
        if not stage.stat().st_size or (expected and stage.stat().st_size != int(expected)):
            raise OSError("Incomplete download")
        stage.replace(path)


if __name__ == "__main__":
    for filename in ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin"):
        download("https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/" + filename,
                 MODELS / "tiny" / filename)
    for path in (VOICE, VOICE.with_suffix(".onnx.json")):
        download("https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium/"
                 + path.name + "?download=true", path)
    from piper import PiperVoice
    from faster_whisper import WhisperModel
    PiperVoice.load(str(VOICE))
    WhisperModel(str(MODELS / "tiny"), device="cpu", compute_type="int8", local_files_only=True)
