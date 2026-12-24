"""Optional desktop smoke test using synthetic video, a temporary archive and no model.
Run directly from a Tk-enabled development environment. Keep the window visible.
"""

import os, time, tempfile, subprocess
from pathlib import Path
from backseat.app import Desktop, tk, messagebox

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["BACKSEAT_DATA"] = tmp
        root = tk.Tk()
        root.withdraw()
        app = Desktop(root)
        app.root.deiconify()
        app.root.geometry("940x680+12+18")
        clip = Path(tmp) / "Synthetic.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=160x90:r=24:d=1200",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                str(clip),
            ],
            check=True,
        )
        assert app.config()["mode"] == "Off" and app.source.get() == "Media"

        def confirm_synthetic(title, message, **kwargs):
            return title == "Start observing?" and message.startswith("Synthetic.mp4")

        messagebox.askokcancel = confirm_synthetic
        app.file = str(clip)
        app.series.set("Synthetic test")
        app.episode.set("Episode 1")
        root.update()
        start = time.time()
        app.start()
        paused = False
        last = 0
        while app.s.running:
            root.update()
            if app.s.count > 1000 and not paused:
                paused = True
                app.toggle()
                saved = app.s.count
                for _ in range(30):
                    root.update()
                    time.sleep(0.01)
                assert saved == app.s.count
                app.toggle()
                print("pause resume", saved)
            if app.s.count - last >= 5000:
                print("progress", app.s.count, round(time.time() - start))
                last = app.s.count
            if app.s.paused.is_set() or time.time() - start > 900:
                app.stop()
            time.sleep(0.004)
        ids = app.db.visual_ids(app.s.session)
        print(app.msg.get(), len(ids), round(time.time() - start))
        assert len(ids) == 28800
        assert app.db.get(ids[-1])["evidence"][0]["frame_number"] == 28800
        sid = app.s.session
        app.close()
        from backseat.core import Archive
        from backseat.sequence import review
        from backseat.session import FrameSequence
        from PIL import Image

        a = Archive(tmp)
        assert a.store.sessions("Synthetic test")[0]["episode"] == "Episode 1"
        ids = a.store.visual_ids(sid)
        assert len(ids) == 28800
        for n, key in enumerate(ids):
            r = a.store.get(key)
            assert (
                a.frame(r)
                and abs(r["evidence"][0]["offset_seconds"] - n / 24) < 0.00001
            )
        print("all 28800 files and timestamps verified after restart")

        class LocalCounter:
            def __init__(self):
                self.calls = self.grids = self.notes = 0

            def react(self, row, context, first):
                self.calls += 1
                for r in row.get("_frames", []):
                    with Image.open(r["image_path"]) as im:
                        assert im.size == (1536, 960)
                        im.verify()
                    self.grids += 1
                return "offline coverage check"

        counter = LocalCounter()
        seen = []
        review(
            counter,
            {},
            [],
            True,
            FrameSequence(a, [(sid, ids)]),
            lambda: True,
            lambda i, n: print("offline", i, n) if i % 50 == 0 else None,
            lambda group, t: seen.extend(r["id"] for r in group),
        )
        assert seen == ids and counter.grids == 1800 and counter.calls == 201
        print("offline only", len(seen), counter.grids, counter.calls)
        a.store.close()
