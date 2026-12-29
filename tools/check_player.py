"""Exercise real local torrent playback with generated test signals. Run with Python and FFmpeg."""
from pathlib import Path
import sys
import subprocess
import tempfile
import time
import json
import libtorrent as lt
from PySide6.QtCore import Qt, Signal, QEvent, QUrl
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtMultimedia import QMediaPlayer
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mrtor.media_dialog import MediaDialog
from mrtor.worker import Worker
from mrtor.config import Settings
from mrtor.storage import Storage


class Host(QWidget):
    command = Signal(str, object)


def fixtures(folder):
    def ff(*args):
        subprocess.run([sys.argv[1], "-loglevel", "error", *args], check=True, cwd=folder)
    def tone(freq, seconds):
        return ["-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=48000:duration={seconds}"]
    (folder/"text.srt").write_text("1\n00:00:00,000 --> 00:00:14,999\nMrTor subtitle test\n", encoding="utf8")
    for suffix, codec, sub in [("mkv","mpeg4","srt"), ("mp4","libx264","mov_text")]:
        ff("-f","lavfi","-i","testsrc2=size=480x270:rate=15:duration=15",
           *tone(440,15), *tone(880,15), "-i","text.srt",
           "-map","0:v","-map","1:a","-map","2:a","-map","3:s",
           "-metadata:s:a:0","language=eng","-metadata:s:a:1","language=rus",
           "-c:v",codec,"-ac","2","-c:a","aac","-c:s",sub,"video."+suffix)
    for i, (ext, hz) in enumerate([("flac",110),("wav",880),("mp3",3520),("m4a",220),("ogg",1760)]):
        ff(*tone(hz, 6),"-ac","2","-ar","44100" if i>=3 else "48000",f"0{i+1}.{ext}")


def check(app, root):
    album = root/"Album"
    album.mkdir()
    fixtures(album)
    store = Storage(root/"profile")
    store.save_settings(Settings(download_path=str(root), port=0, dht=False, upnp=False,
                                 natpmp=False, listen_ipv6=False, tray=False))
    store.close()
    worker = Worker(root/"profile")
    worker.start()
    host = Host()
    host.command.connect(worker.command, Qt.ConnectionType.QueuedConnection)
    d = MediaDialog(host)
    d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    d.audio.setMuted(True)
    print('Output format', d.audio.device().preferredFormat(), flush=True)
    player = d.player
    urls = []
    worker.playback_context.connect(lambda context: d.set_context(*context))
    worker.playback_url.connect(lambda *args: urls.append(args[-1]))
    worker.playback_url.connect(d.play_stream)
    def wait(cond, label, timeout=12):
        end = time.monotonic()+timeout
        while time.monotonic() < end:
            app.processEvents()
            if cond():
                return
            time.sleep(.01)
        raise AssertionError((label, urls, player.position(), player.errorString(), d.status.text()))
    try:
        storage = lt.file_storage()
        for item in sorted(album.iterdir()):
            if item.suffix != ".srt":
                storage.add_file("Album/"+item.name,item.stat().st_size)
        torrent = lt.create_torrent(storage,16384,lt.create_torrent.v1_only)
        torrent.set_priv(True)
        lt.set_piece_hashes(torrent,str(root))
        key,_ = worker.engine.add(bytes(lt.bencode(torrent.generate())),path=str(root))
        wait(lambda: worker.engine.update()[0].complete,"seed")
        ids = {Path(row[1]).name: row[0] for row in worker.engine.details(key,"files")}
        def play(name):
            d.stop()
            player.setSource(QUrl())
            worker.command("playback", (key,ids[name]))
            wait(lambda: urls[-1:]==[name] and player.position()>150, name)
        for name in ("video.mkv","video.mp4"):
            play(name)
            assert len(player.audioTracks())==2 and len(player.subtitleTracks())==1
            tap = d.tap
            frequencies=[]
            def detect(buf):
                if buf.isValid():
                    x=memoryview(buf.constData()).cast("B").cast("f")[::2] if d.sink else memoryview(buf.constData()).cast("B").cast("h")
                    if len(x)>500:
                        frequencies.append(sum(a<0<=b for a,b in zip(x,x[1:]))*48000/len(x))
            tap.audioBufferReceived.connect(detect)
            player.setAudioBufferOutput(tap)
            for i,hz in [(1,880),(0,440)]:
                frequencies.clear()
                d.tracks.activated.emit(i)
                wait(lambda: player.activeAudioTrack()==i and sum(abs(f-hz)<60 for f in frequencies)>2, f"{hz} Hz")
            tap.audioBufferReceived.disconnect(detect)
            if d.sink:
                wait(lambda:d.sink.processedUSecs()>100000,"video sink",3)
            d.subs.activated.emit(1)
            wait(lambda: player.activeSubtitleTrack()==0, "subtitles on")
            wait(lambda: "MrTor subtitle test" in player.videoSink().subtitleText(), "subtitle text",3)
            d.subs.activated.emit(0)
            wait(lambda: player.activeSubtitleTrack()==-1, "subtitles off")
            wait(lambda: not player.videoSink().subtitleText(), "subtitle clear",3)
            d._seek(500)
            wait(lambda: player.position()>=7400 and player.videoSink().videoFrame().isValid(),"seek")
            d.snapshot()
            print(name, "two decoded frequencies, subtitles, seek, PNG", flush=True)
        assert len(list(album.glob("*.png")))==2
        play("01.flac")
        assert d.playlist.count()==5
        s=d.spectrum
        wait(lambda: s.pulse.isActive() and max(s.levels)>.1, "WebGL + audio")
        def js(code):
            result=[]
            s.fluid.page().runJavaScript(code,result.append)
            wait(lambda: result,"script")
            return result[0]
        wait(lambda: js("frames")>6,"frames")
        stats=json.loads(js("""(()=>{
            const data=new Uint8Array(288*160*4)
            gl.bindFramebuffer(gl.FRAMEBUFFER,ink.fb)
            gl.readPixels(0,0,288,160,gl.RGBA,gl.UNSIGNED_BYTE,data)
            gl.bindFramebuffer(gl.FRAMEBUFFER,null)
            return JSON.stringify([frames,energy,gl.getError(),data.filter((v,i)=>i%4!==3 && v>10).length])
        })()"""))
        print("WebGL frames, bands, GL error, dye samples",stats,flush=True)
        assert stats[2]==0 and stats[3]>100
        assert js("Math.max(...energy)>0 && gl.getError()===0")
        if d.sink:
            wait(lambda:d.sink.processedUSecs()>100000,"sink",3)
            print("Audio sink microseconds",d.sink.processedUSecs(),d.sink.error(),flush=True)
            assert d.sink.processedUSecs()>100000
        player.pause()
        wait(lambda: not s.pending,"pause")
        count=js("frames")
        before=time.monotonic()
        wait(lambda: time.monotonic()-before>.15,"pause duration")
        assert js("frames")==count
        player.play()
        wait(lambda: js("frames")>count,"resume")
        d._seek(910)
        wait(lambda: urls[-1]=="02.wav" and player.position()>250,"automatic next")
        d.next.click()
        wait(lambda: urls[-1]=="03.mp3" and player.position()>250,"next")
        d.prev.click()
        wait(lambda: urls[-1]=="02.wav" and player.position()>250,"previous")
        d.playlist.activated.emit(2)
        wait(lambda: urls[-1]=="03.mp3" and player.position()>250,"select")
        for idx,name in [(3,"04.m4a"),(4,"05.ogg")]:
            d.playlist.activated.emit(idx)
            wait(lambda: urls[-1]==name and player.position()>350, name)
            if d.sink:
                wait(lambda:d.sink.processedUSecs()>100000,"album sink",3)
        d.stop()
        assert player.playbackState()==QMediaPlayer.PlaybackState.StoppedState
        print("PASS", urls,flush=True)
    finally:
        d.close()
        worker.shutdown()
        wait(lambda: worker.engine is None,"shutdown")
        host.deleteLater()
        app.sendPostedEvents(None,QEvent.Type.DeferredDelete)


if __name__=="__main__":
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(["MrTor player test"])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory(dir=ROOT/".runtime",ignore_cleanup_errors=True) as folder:
        check(app,Path(folder))
