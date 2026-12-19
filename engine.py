import os
import json
import shutil
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


def render(source, folder, start=0, duration=0, width=720, crop=False, mute=False, voice=None):
    if width not in (720, 1080) or not (0 <= start < 86400 and 0 <= duration < 86400):
        raise ValueError("Kiểm tra thời gian và độ phân giải.")
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    target = folder / f"reup_{uuid4().hex[:12]}.mp4"
    if target.exists() or target.with_suffix(".json").exists():
        raise FileExistsError("Tên tệp xuất đã tồn tại. Hãy thử xuất lại.")
    size = f"{width}:{width*16//9}"
    mode = "increase" if crop else "decrease"
    layout = "crop=" + size if crop else f"pad={size}:(ow-iw)/2:(oh-ih)/2:0x101827"
    vf = f"scale={size}:force_original_aspect_ratio={mode}:force_divisible_by=2,{layout},setsar=1,fps=30"
    cmd = [FF, "-nostdin", "-v", "error", "-n", "-xerror", "-abort_on", "empty_output_stream",
           "-ss", str(start), "-i", str(Path(source).resolve())]
    if voice:
        cmd += ["-i", str(Path(voice).resolve())]
    cmd += ["-map", "0:V:0", "-vf", vf]
    if voice:
        cmd += ["-map", "1:a:0", "-af", "apad", "-shortest"]
    elif mute:
        cmd += ["-an"]
    else:
        cmd += ["-map", "0:a:0?"]
    if duration:
        cmd += ["-t", str(duration)]
    cmd += ["-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "22",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]
    # FFmpeg -n có thể trả mã 0 khi tên trùng. Chỉ công bố tệp do lần dựng này tạo.
    with TemporaryDirectory(dir=folder) as tmp:
        staged = Path(tmp) / "video.mp4"
        audio = Path(voice).resolve() if voice else None
        if audio and audio.name == "reup_vi.wav" and audio.parent.parent == Path(__file__).resolve().parent / "data" / "speech":
            meta = json.loads(audio.with_suffix(".json").read_text(encoding="utf-8"))
            if meta != [str(Path(source).resolve()), start, duration]:
                raise ValueError("Nguồn hoặc đoạn cắt đã đổi. Hãy tạo lại lời bình AI.")
            shutil.copyfile(audio.with_suffix(".srt"), Path(tmp) / "captions.srt")
            i = cmd.index("-vf") + 1
            cmd[i] += ",subtitles=captions.srt:force_style='FontSize=14,MarginV=34,Outline=1'"
        cmd.append(str(staged.resolve()))
        result = subprocess.run(cmd, cwd=tmp, stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode or not staged.is_file() or not staged.stat().st_size:
            raise RuntimeError(result.stderr.decode(errors="replace")[-600:] or "Không có khung hình.")
        # Tránh ghi đè cả khi tệp đích xuất hiện trong lúc dựng.
        if os.name == "nt":
            staged.rename(target)
        else:
            target.hardlink_to(staged)
    return target
