import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path

from cf.render import Renderer, RenderError, job_expect

OLD_TIME = time.mktime((2026, 11, 8, 10, 11, 12, 0, 0, -1))
PREV = "prev-20261108-101112"


class FakeProject:
    def __init__(self, out, canvas, body):
        self.out, self.canvas, self.body = out, canvas, body
        self.jobs = []

    def GetRenderJobList(self):
        return self.jobs

    def SetRenderSettings(self, settings):
        return True

    def AddRenderJob(self):
        self.jobs.append(dict(job_expect(self.canvas), JobId="job-1", TargetDir=str(self.out.parent),
                              OutputFilename=self.out.name))
        return "job-1"

    def StartRendering(self, jobs):
        self.out.write_bytes(self.body)
        return True

    def GetRenderJobStatus(self, job_id):
        return {"JobStatus": "Complete", "CompletionPercentage": 100}


class FakeDriver:
    def __init__(self, project):
        self.project = project

    def call(self, fn, *args):
        return fn(*args)


class RenderMoveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.footage = Path(tmp.name) / "w1"
        self.reel = self.footage / "reels" / "short-01"
        self.dir = self.reel / "out"
        self.dir.mkdir(parents=True)
        (self.footage / "clip_manifest.json").write_text(json.dumps({"footage": "w1"}))
        self.out = self.dir / "short-01.mp4"

    def renderer(self, body, out=None):
        r = Renderer(self.reel, self.footage, None, out, None)
        r.d = FakeDriver(FakeProject(r.out, r.canvas, body))
        return r

    def rerender(self, body, out=None):
        r = self.renderer(body, out)
        r.render(r.queue())
        return r

    def old(self, name, body=b"old"):
        path = self.dir / name
        path.write_bytes(body)
        os.utime(path, (OLD_TIME, OLD_TIME))
        return path

    def prev_folders(self):
        return sorted(p.name for p in self.dir.iterdir() if p.is_dir())

    def test_first_render_lands_at_the_reel_path_with_no_prev_folder(self):
        self.rerender(b"new")
        self.assertEqual(self.out.read_bytes(), b"new")
        self.assertEqual(self.prev_folders(), [])

    def test_rerender_moves_the_old_file_to_a_prev_folder_named_after_its_time(self):
        self.old("short-01.mp4")
        r = self.rerender(b"new")
        self.assertEqual(self.out.read_bytes(), b"new")
        self.assertEqual(self.prev_folders(), [PREV])
        self.assertEqual((self.dir / PREV / "short-01.mp4").read_bytes(), b"old")
        self.assertEqual(r.report["previous"], str(self.dir.resolve() / PREV))

    def test_two_rerenders_with_the_same_time_keep_both_earlier_files(self):
        self.old("short-01.mp4", b"first")
        self.rerender(b"second")
        os.utime(self.out, (OLD_TIME, OLD_TIME))
        self.rerender(b"third")
        self.assertEqual(self.out.read_bytes(), b"third")
        self.assertEqual(self.prev_folders(), [PREV, f"{PREV}-2"])
        self.assertEqual((self.dir / PREV / "short-01.mp4").read_bytes(), b"first")
        self.assertEqual((self.dir / f"{PREV}-2" / "short-01.mp4").read_bytes(), b"second")

    def test_an_existing_prev_folder_is_left_alone(self):
        (self.dir / PREV).mkdir()
        (self.dir / PREV / "short-01.mp4").write_bytes(b"older")
        self.old("short-01.mp4")
        self.rerender(b"new")
        self.assertEqual((self.dir / PREV / "short-01.mp4").read_bytes(), b"older")
        self.assertEqual((self.dir / f"{PREV}-2" / "short-01.mp4").read_bytes(), b"old")

    def test_normalized_file_and_reports_of_that_render_move_with_it(self):
        self.old("short-01.mp4")
        self.old("short-01.normalized.mp4", b"old loud")
        self.old("render-check.json", b"{}")
        self.old("render-report.json", b"{}")
        self.rerender(b"new")
        self.assertEqual(sorted(p.name for p in (self.dir / PREV).iterdir()),
                         ["render-check.json", "render-report.json", "short-01.mp4", "short-01.normalized.mp4"])
        self.assertEqual(sorted(p.name for p in self.dir.iterdir() if p.is_file()), ["short-01.mp4"])

    def test_a_normalized_file_with_no_render_beside_it_still_moves(self):
        self.old("short-01.normalized.mp4", b"old loud")
        self.rerender(b"new")
        self.assertEqual((self.dir / PREV / "short-01.normalized.mp4").read_bytes(), b"old loud")

    def test_rerender_leaves_the_other_variants_in_place(self):
        self.old("short-01.mp4")
        for name in ("short-01.ambience.mp4", "short-01.shorts.mp4", "short-01.hdr.mp4", "render-check.hdr.json"):
            self.old(name)
        self.rerender(b"new")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir() if p.is_file()),
                         ["render-check.hdr.json", "short-01.ambience.mp4", "short-01.hdr.mp4", "short-01.mp4",
                          "short-01.shorts.mp4"])

    def test_variant_rerender_moves_only_that_variant(self):
        self.old("short-01.mp4", b"main")
        self.old("render-check.json", b"{}")
        self.old("short-01.hdr.mp4", b"old hdr")
        self.old("render-check.hdr.json", b"{}")
        self.rerender(b"new hdr", self.dir / "short-01.hdr.mp4")
        self.assertEqual(sorted(p.name for p in (self.dir / PREV).iterdir()),
                         ["render-check.hdr.json", "short-01.hdr.mp4"])
        self.assertEqual(self.out.read_bytes(), b"main")
        self.assertTrue((self.dir / "render-check.json").exists())

    def test_a_failed_move_stops_before_any_job_is_queued(self):
        self.old("short-01.mp4")
        r = self.renderer(b"new")
        self.dir.chmod(0o555)
        self.addCleanup(self.dir.chmod, 0o755)
        with self.assertRaisesRegex(RenderError, "could not move the old render"):
            r.queue()
        self.assertEqual(r.d.project.jobs, [])
        self.assertEqual(self.out.read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
