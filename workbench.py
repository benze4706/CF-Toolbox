"""Per-user data and immutable v1.1 history. No link or proxy credentials in SQLite."""
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import downloads
import jobs
import resume
import settings
import storage
from tasks import guard

BASE = Path(__file__).resolve().parent
VERSION = "1.1.0-alpha.2"
PROJECT = "https://github.com/benze4706/CF-Toolbox"
API = "https://api.github.com/repos/benze4706/CF-Toolbox/releases/latest"


def init_data():
    portable = (BASE / "portable.flag").exists()
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share"))
    root = BASE / "Data" if portable else local / "CF-Toolbox"
    root.mkdir(parents=True, exist_ok=True)
    storage.ROOT = downloads.ROOT = root
    settings.PREFS = root / "settings.json"
    settings.CONFIG = root / "sources.json"
    return root, portable


def check_update(proxy, stop):
    release = json.loads(downloads.download(API, proxy, stop))
    tag = release.get("tag_name", "")
    match = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", tag)
    if not match or release.get("draft") or release.get("prerelease"):
        raise ValueError("无法识别稳定版版本号")
    target = tuple(map(int, match.groups(default="0")))
    current = tuple(map(int, VERSION.split("-")[0].split(".")))
    newer = target > current or (target == current and "-" in VERSION)
    return tag, newer, str(release.get("body") or "")[:4000]


def get_asset(tag, portable, proxy, stop, folder):
    if not re.fullmatch(r"v?\d+\.\d+(?:\.\d+)?", tag):
        raise ValueError("无效版本")
    release = json.loads(downloads.download(API, proxy, stop))
    if release.get("tag_name") != tag or release.get("prerelease") or release.get("draft"):
        raise ValueError("发行信息已变化，请重新检查")
    suffix = "Windows-x64.zip" if portable else "Setup-x64.exe"
    name = f"CF-Toolbox-{tag}-{suffix}"
    url = f"{PROJECT}/releases/download/{tag}/{name}"
    asset = next((a for a in release["assets"] if a.get("browser_download_url") == url), {})
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("缺少匹配文件或 SHA-256，请查看发行页")
    data = downloads.download(url, proxy, stop, 300*1024*1024, 300)
    if "sha256:" + hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("校验不通过，已放弃更新")
    guard(stop)
    folder.mkdir(exist_ok=True)
    dest = folder / name
    tmp = dest.with_suffix(".part")
    try:
        tmp.write_bytes(data)
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest


class Archive:
    def __init__(self, root):
        self.file = root / "history.sqlite3"
        with closing(self.connect()) as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS batches(
                    id INTEGER PRIMARY KEY, token TEXT UNIQUE, stamp TEXT,
                    network TEXT, host TEXT, mode TEXT, payload TEXT,
                    count INTEGER, valid INTEGER);
                CREATE INDEX IF NOT EXISTS recent ON batches(network,stamp DESC);
                PRAGMA user_version=1;
            """)

    def connect(self):
        return sqlite3.connect(self.file, timeout=5)

    def save(self, batch):
        meta = batch.meta
        folder = batch.directory
        key = meta.get("run_id") or (folder.name if folder else os.urandom(16).hex())
        stamp = datetime.now()
        if folder:
            try:
                stamp = datetime.strptime(folder.name[:22], "%Y%m%d_%H%M%S_%f")
            except ValueError:
                stamp = datetime.fromtimestamp(folder.stat().st_mtime)
        payload = json.dumps(dict(tags={k:sorted(v) for k,v in batch.tags.items()},
                                  rows=batch.rows, scope=batch.scope, failed=batch.failed,
                                  origins=batch.origins), ensure_ascii=False)
        with closing(self.connect()) as con, con:
            return con.execute("INSERT OR IGNORE INTO batches VALUES(NULL,?,?,?,?,?,?,?,?)",
                (str(key), stamp.isoformat(timespec="microseconds"),meta.get("network") or "默认网络",
                 meta.get("host",""), meta.get("mode","旧版记录"),payload,
                 len(batch.tags),len(batch.rows))).rowcount

    def history(self, network=None):
        sql = "SELECT id,stamp,network,host,mode,count,valid FROM batches"
        args = ()
        if network:
            sql += " WHERE network=?"
            args = (network,)
        with closing(self.connect()) as con:
            return con.execute(sql+" ORDER BY stamp DESC,id DESC",args).fetchall()

    def load(self, key):
        with closing(self.connect()) as con:
            body,network,host,mode = con.execute(
                "SELECT payload,network,host,mode FROM batches WHERE id=?",(key,)).fetchone()
        d = json.loads(body)
        return jobs.Batch(tags={k:set(v) for k,v in d["tags"].items()}, rows=d["rows"],
                          scope=d["scope"], failed=d["failed"], origins=d["origins"],
                          meta=dict(network=network,host=host,mode=mode))

    def migrate(self, source, stop):
        folder = source / "results" if (source / "results").is_dir() else source
        added = skipped = errors = 0
        for f in sorted(folder.glob("*/candidates.txt")):
            guard(stop)
            try:
                if self.save(resume.read_batch(f.parent)):
                    added += 1
                else:
                    skipped += 1
            except (ValueError, TypeError, OSError, KeyError, AttributeError, sqlite3.Error):
                errors += 1
        return f"已导入 {added} 批，重复 {skipped} 批，异常 {errors} 批"

    def backup(self, path):
        with closing(self.connect()) as source, closing(sqlite3.connect(path)) as target:
            source.backup(target)

