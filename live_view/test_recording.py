import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from recording import FrameRecorder


class RecordingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / "recordings"
        self.recorder = FrameRecorder(self.folder)
        self.metadata = {"detectors": [{"name": "test </script> detector"}], "geometry": []}
        self.frame = dict(id=1, segment=2, time_start_s=2., time_center_s=2.02,
                          time_end_s=2.05, count=5, values=[1.23456789012345])

    async def test_opt_in_exact_values_and_self_contained_movie(self):
        self.recorder.add(self.frame)
        self.assertFalse(self.folder.exists())
        self.recorder.start(self.metadata, {"baseline": [3., 4.]}, 30, 700, 0)
        self.recorder.add(self.frame)
        self.recorder.finish("user_stopped")
        await self.recorder.close()
        last = self.recorder.last
        data = json.loads((self.folder / (last["id"] + ".json")).read_text())
        self.assertEqual(data["frames"], [self.frame])
        self.assertEqual(data["metadata"], self.metadata)
        html = (self.folder / (last["id"] + ".html")).read_text()
        embedded = html.split('<script id="recording-data" type="application/json">')[1].split('</script>')[0]
        self.assertEqual(json.loads(embedded), data)
        self.assertNotIn("test </script>", html)
        self.assertEqual(data["stop_reason"], "user_stopped")

    async def test_duration_finishes_and_empty_recording_writes_nothing(self):
        self.recorder.start(self.metadata, {}, .01, 700, 0)
        await asyncio.sleep(.03)
        self.assertIsNone(self.recorder.active)
        self.assertFalse(self.folder.exists())
        self.assertIn("No new frames", self.recorder.error)

    async def test_segment_end_and_final_partial_frame_preserved(self):
        self.recorder.start(self.metadata, {}, 30, 700, 0)
        self.recorder.add(self.frame)
        self.recorder.finish("segment_changed")
        self.recorder.add(dict(self.frame, segment=3))
        await self.recorder.close()
        self.assertEqual(self.recorder.last["frames"], 1)
        self.assertEqual(self.recorder.last["reason"], "segment_changed")

    async def test_name_during_saving_and_after_completion_preserves_values(self):
        self.recorder.start(self.metadata, {}, 30, 700, 0)
        rid=self.recorder.snapshot()['current_id']
        await self.recorder.rename(rid,'First name')
        self.assertEqual(self.recorder.active['name'],'First name')
        self.recorder.add(self.frame)
        self.recorder.finish()
        await self.recorder.rename(rid,'During save')
        path=self.folder/(rid+'.json')
        before=json.loads(path.read_text())
        await self.recorder.rename(rid,'Final </script> name')
        after=json.loads(path.read_text())
        self.assertEqual(after.pop('name'),'Final </script> name')
        before.pop('name');self.assertEqual(after,before)
        html=(self.folder/(rid+'.html')).read_text()
        embedded=html.split('<script id="recording-data" type="application/json">')[1].split('</script>')[0]
        self.assertEqual(json.loads(embedded)['name'],'Final </script> name')
        self.assertEqual(self.recorder.snapshot()['name'],'Final </script> name')
        with self.assertRaises(ValueError): await self.recorder.rename('wrong-id','oops')
        with self.assertRaises(ValueError): await self.recorder.rename(rid,'x'*121)
        await self.recorder.rename(rid,'')
        self.assertEqual(self.recorder.last['name'],'')
        restored=FrameRecorder(self.folder)
        self.assertEqual(restored.last['id'],rid)
        await restored.rename(rid,'After restart')
        self.assertEqual(restored.last['name'],'After restart')

    async def test_invalid_duration_and_double_start_rejected(self):
        for duration in (-1, 0, float('nan'), 601):
            with self.assertRaises(ValueError):
                self.recorder.start(self.metadata, {}, duration, 700, 0)
        self.recorder.start(self.metadata, {}, 30, 700, 0)
        with self.assertRaises(ValueError):
            self.recorder.start(self.metadata, {}, 30, 700, 0)
        await self.recorder.close()


if __name__ == "__main__":
    unittest.main()
