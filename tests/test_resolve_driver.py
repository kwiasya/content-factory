"""ResolveDriver against fakes (the S11 png probe still, tests/fake_resolve.py). No Resolve."""

import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from cf import resolve_driver
from cf.resolve_driver import ResolveDriver, ResolveError
from fake_resolve import World, driver


class FakeStill:
    """A png laid at 108100 with Resolve's 5 s default: 150 frames, nothing left past the end edit."""

    def __init__(self, start=108100, end=108250, honours_set=True):
        self.start, self.end, self.right, self.honours_set = start, end, 0, honours_set
        self.calls = []

    def GetStart(self):
        return self.start

    def GetEnd(self):
        return self.end

    def GetRightOffset(self):
        return self.right

    def SetRightOffset(self, n):
        self.calls.append(n)
        if self.honours_set:
            self.end -= n - self.right
            self.right = n
        return True


class TrimItemEndTest(unittest.TestCase):
    def setUp(self):
        self.d = ResolveDriver()
        patcher = mock.patch.object(ResolveDriver, "_require_safe_project", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_still_is_trimmed_to_the_planned_end(self):
        still = FakeStill()
        self.assertEqual(self.d.trim_item_end_verified(still, 108145), 108145)
        self.assertEqual((still.calls, still.start, still.end), ([105], 108100, 108145))

    def test_nothing_to_do_when_the_end_is_already_there(self):
        still = FakeStill(end=108145)
        self.assertEqual(self.d.trim_item_end_verified(still, 108145), 108145)
        self.assertEqual(still.calls, [])

    def test_refuses_to_extend_a_still_shorter_than_planned(self):
        still = FakeStill()
        with self.assertRaisesRegex(ResolveError, "shorter than planned"):
            self.d.trim_item_end_verified(still, 108300)
        with self.assertRaises(ResolveError):
            self.d.trim_item_end_verified(still, 108100)
        self.assertEqual(still.calls, [])

    def test_a_trim_that_does_not_read_back_fails(self):
        still = FakeStill(honours_set=False)
        with self.assertRaisesRegex(ResolveError, "trim to 108145: returned True, end reads 108250"):
            self.d.trim_item_end_verified(still, 108145)



def portrait_world(**kw) -> World:
    w = World(project="cf-x", **kw)
    w.current.settings.update(timelineResolutionWidth="1080", timelineResolutionHeight="1920", timelineFrameRate=30.0)
    return w


class CreateTimelineTest(unittest.TestCase):
    def test_create_timeline_default_still_replaces(self):
        w = portrait_world(existing_timelines=["T"])
        old = w.current.timelines[0]
        driver(w).create_timeline("T", 1080, 1920, 30)
        settings = [{"useCustomSettings": "1"}, {"timelineResolutionWidth": "1080"},
                    {"timelineResolutionHeight": "1920"}, {"timelineFrameRate": "30"}]
        want = [("mp", "DeleteTimelines", (["T"],)), ("mp", "CreateEmptyTimeline", ("T",)),
                ("project", "SetCurrentTimeline", ("T",))]
        for kv in settings:
            want += [("timeline:T", "SetSettings", (kv,)), ("timeline:T", "GetSettings", ())]
        want.append(("timeline:T", "GetSettings", ()))
        self.assertEqual(w.calls, want)
        self.assertNotIn(old, w.current.timelines)

    def test_create_timeline_replace_false_refuses_and_deletes_nothing(self):
        w = portrait_world(existing_timelines=["T"])
        before = list(w.current.timelines)
        with self.assertRaisesRegex(ResolveError, "timeline 'T' exists"):
            driver(w).create_timeline("T", 1080, 1920, 30, custom=False, replace=False)
        self.assertEqual(w.current.timelines, before)
        self.assertNotIn("DeleteTimelines", w.methods())
        self.assertNotIn("CreateEmptyTimeline", w.methods())

    def test_create_timeline_folder_sets_the_bin_first(self):
        w = portrait_world()
        d = driver(w)
        bin_ = d.get_or_create_bin("demo timelines")
        w.calls.clear()
        tl = d.create_timeline("demo 9x16 b001", 1080, 1920, 30, custom=False, replace=False, folder=bin_)
        m = w.methods("mp")
        self.assertLess(m.index("SetCurrentFolder"), m.index("CreateEmptyTimeline"))
        self.assertEqual([c.name for c in bin_.clips if c.kind == "Timeline"], ["demo 9x16 b001"])
        self.assertIs(tl.folder, bin_)


HOLDER = """
import fcntl, os, sys, time
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o644)
fcntl.flock(fd, fcntl.LOCK_EX)
os.ftruncate(fd, 0); os.write(fd, str(os.getpid()).encode())
print("held", flush=True)
time.sleep(30)
"""


class ResolveLockTest(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "cf-resolve.lock"

    def test_resolve_lock_times_out_while_another_process_holds_it(self):
        holder = subprocess.Popen([sys.executable, "-c", HOLDER, str(self.path)], stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline().strip(), "held")
        t0 = time.monotonic()
        with self.assertRaisesRegex(ResolveError, rf"another Resolve job holds .*cf-resolve.lock \(pid {holder.pid}\)"):
            with resolve_driver.resolve_lock(timeout_s=1, path=self.path):
                pass
        self.assertLess(time.monotonic() - t0, 5)

    def test_resolve_lock_releases_on_exit(self):
        with resolve_driver.resolve_lock(timeout_s=1, path=self.path) as got:
            self.assertEqual(got, self.path)
            self.assertEqual(self.path.read_text(), str(__import__("os").getpid()))
        with resolve_driver.resolve_lock(timeout_s=1, path=self.path):
            pass
        probe = subprocess.run([sys.executable, "-c",
                                "import fcntl, os, sys; fd = os.open(sys.argv[1], os.O_RDWR); "
                                "fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); print('ok')", str(self.path)],
                               capture_output=True, text=True)
        self.assertEqual(probe.stdout.strip(), "ok")

    def test_resolve_lock_is_reentrant_in_one_process(self):
        with resolve_driver.resolve_lock(timeout_s=1, path=self.path):
            t0 = time.monotonic()
            with resolve_driver.resolve_lock(timeout_s=5, path=self.path) as inner:
                self.assertEqual(inner, self.path)
            self.assertLess(time.monotonic() - t0, 0.5)
            probe = subprocess.run([sys.executable, "-c",
                                    "import fcntl, os, sys; fd = os.open(sys.argv[1], os.O_RDWR)\n"
                                    "try:\n    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); print('free')\n"
                                    "except BlockingIOError:\n    print('held')", str(self.path)],
                                   capture_output=True, text=True)
            self.assertEqual(probe.stdout.strip(), "held")

    def test_resolve_lock_path_ignores_tmpdir(self):
        with mock.patch.dict("os.environ", {"TMPDIR": str(self.path.parent)}):
            __import__("os").environ.pop("CF_RESOLVE_LOCK", None)
            tempfile.tempdir = None
            try:
                with resolve_driver.resolve_lock(timeout_s=5) as got:
                    self.assertEqual(got, Path("/tmp/cf-resolve.lock"))
            finally:
                tempfile.tempdir = None
        with mock.patch.dict("os.environ", {"CF_RESOLVE_LOCK": str(self.path)}):
            with resolve_driver.resolve_lock(timeout_s=1) as got:
                self.assertEqual(got, self.path)


SETTINGS = (("ExportVideo", True), ("FormatWidth", 1080), ("FormatHeight", 1920), ("ExportSubtitle", False))


class RenderTimelineTest(unittest.TestCase):
    def world(self, **kw):
        w = portrait_world(existing_timelines=["demo 9x16 b001", "demo 9x16 b002"], **kw)
        w.current.current_timeline = w.current.timelines[0]
        return w

    def test_render_timeline_sets_the_named_timeline_and_refuses_an_existing_file(self):
        w = self.world()
        out = Path(tempfile.mkdtemp()) / "out" / "demo-9x16-b002.mp4"
        got = driver(w).render_timeline("demo 9x16 b002", out, fmt="mp4", codec="H264", settings=SETTINGS, poll=0)
        self.assertEqual(got["status"]["JobStatus"], "Complete")
        self.assertEqual(got["job"]["TimelineName"], "demo 9x16 b002")
        self.assertTrue(out.is_file())
        self.assertEqual(w.page, "edit")
        rs = [c[2][0] for c in w.calls if c[1] == "SetRenderSettings"]
        self.assertEqual(rs, [dict([kv]) for kv in SETTINGS] + [
            {"SelectAllFrames": True}, {"TargetDir": str(out.parent)}, {"CustomName": "demo-9x16-b002"},
            {"UseUniqueFilenames": False}])
        m = w.methods("project")
        self.assertLess(m.index("SetCurrentTimeline"), m.index("SetCurrentRenderMode"))
        self.assertLess(m.index("AddRenderJob"), m.index("StartRendering"))
        w.calls.clear()
        with self.assertRaisesRegex(ResolveError, "exists"):
            driver(w).render_timeline("demo 9x16 b002", out, fmt="mp4", codec="H264", settings=SETTINGS, poll=0)
        self.assertNotIn("AddRenderJob", w.methods())
        with self.assertRaisesRegex(ResolveError, "timeline 'nope' not found"):
            driver(w).render_timeline("nope", out.with_name("x.mp4"), fmt="mp4", codec="H264", settings=SETTINGS)

    def test_render_timeline_names_a_rejected_setting(self):
        w = self.world(reject_setting={"FormatHeight"})
        out = Path(tempfile.mkdtemp()) / "demo-9x16-b001.mp4"
        with self.assertRaisesRegex(ResolveError, "FormatHeight"):
            driver(w).render_timeline("demo 9x16 b001", out, fmt="mp4", codec="H264", settings=SETTINGS, poll=0)
        self.assertNotIn("AddRenderJob", w.methods())
        self.assertFalse(out.exists())
        self.assertEqual(w.page, "edit")


if __name__ == "__main__":
    unittest.main()
