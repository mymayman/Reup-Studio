from engine import FF, render
from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess
import unittest
import imageio_ffmpeg as video

class TestRender(unittest.TestCase):
    def test_modes(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp)/"thử video.mp4"
            voice = Path(tmp)/"voice.wav"
            subprocess.run([FF,"-v","error","-f","lavfi","-i","testsrc2=s=320x180:d=2",
                            "-f","lavfi","-i","sine=d=2","-c:v","libx264",str(src)],check=True)
            subprocess.run([FF,"-v","error","-f","lavfi","-i","sine=d=0.4",str(voice)],check=True)
            for options in [{},{"crop":True,"mute":True,"width":1080},{"voice":voice}]:
                path = render(src,tmp,0.25,1,**options)
                stream = video.read_frames(str(path))
                meta = next(stream)
                stream.close()
                w = options.get("width",720)
                self.assertEqual(meta["size"],(w,w*16//9))
                self.assertEqual(bool(meta.get("audio_codec")),not options.get("mute"))
                self.assertAlmostEqual(meta["duration"],1,delta=0.12)
            with self.assertRaises(RuntimeError):
                render(src,tmp,20)

if __name__ == "__main__":
    unittest.main()
