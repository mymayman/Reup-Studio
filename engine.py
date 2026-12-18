from pathlib import Path
from uuid import uuid4
import subprocess
import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


def render(source, folder, start=0, duration=0, width=720, crop=False, mute=False, voice=None):
    if width not in (720, 1080) or not (0 <= start < 86400 and 0 <= duration < 86400):
        raise ValueError("Kiểm tra thời gian và độ phân giải.")
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    target = folder / f"reup_{uuid4().hex[:12]}.mp4"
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
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(target)]
    try:
        result = subprocess.run(cmd, stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            raise RuntimeError(result.stderr.decode(errors="replace")[-600:] or "Không có khung hình.")
        return target
    except Exception:
        target.unlink(missing_ok=True)
        raise
