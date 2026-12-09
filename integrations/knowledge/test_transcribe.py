import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import transcribe as t
class TranscribeTests(unittest.TestCase):
    def test_reject_symlink_and_extension(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            root=Path(d);p=root/"source.wav";p.write_bytes(b"fixture")
            link=root/"link.wav";link.symlink_to(p)
            with self.assertRaises(ValueError):t.read_audio(link)
            with self.assertRaises(ValueError):t.read_audio(root/"source.txt")
            self.assertEqual(t.read_audio(p),(b"fixture",".wav"))
    def test_size_limit(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            p=Path(d)/"fixture.wav";p.write_bytes(b"1234")
            with patch.object(t,"MAX_BYTES",3):
                with self.assertRaises(ValueError):t.read_audio(p)
    def test_language_gate(self):
        with patch.object(t,"read_audio") as read:
            with self.assertRaises(ValueError):t.transcribe("fixture.wav","en")
            read.assert_not_called()
    def test_missing_model_no_download(self):
        with tempfile.TemporaryDirectory(dir="/private/tmp") as d:
            with patch.object(t,"CACHE",Path(d)):
                with self.assertRaises(ValueError):t.model_path()
