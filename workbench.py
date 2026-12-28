"""Per-user data and immutable v1.1 history. No link or proxy credentials in SQLite."""
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import downloads
import jobs
import resume
import settings
import storage
from tasks import guard

BASE = Path(__file__).resolve().parent
VERSION = "1.2"
PROJECT = "https://github.com/benze4706/CF-Toolbox"
API = "https://api.github.com/repos/benze4706/CF-Toolbox/releases/latest"
RELEASES = "https://api.github.com/repos/benze4706/CF-Toolbox/releases?per_page=30"
TAG_API = "https://api.github.com/repos/benze4706/CF-Toolbox/releases/tags/{}"
_VERSION = re.compile(r"v?(\d+)\.(\d+)(?:\.(\d+))?(?:-(alpha|beta|rc)\.(\d+))?")


def version_key(tag):
    """Comparable semantic version key for stable and alpha/beta/rc tags."""
    match = _VERSION.fullmatch(str(tag or ""))
    if not match:
        raise ValueError("无法识别版本号")
    major, minor, patch, stage, number = match.groups()
    base = (int(major), int(minor), int(patch or 0))
    if stage:
        return base + (0, {"alpha": 0, "beta": 1, "rc": 2}[stage], int(number))
    return base + (1, 0, 0)


def is_prerelease(tag):
    match = _VERSION.fullmatch(str(tag or ""))
    return bool(match and match.group(4))


def init_data():
    portable = (BASE / "portable.flag").exists()
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share"))
    root = BASE / "Data" if portable else local / "CF-Toolbox"
    root.mkdir(parents=True, exist_ok=True)
    storage.ROOT = downloads.ROOT = root
    settings.PREFS = root / "settings.json"
    settings.CONFIG = root / "sources.json"
    return root, portable


def check_update(proxy, stop, channel="stable"):
    if channel not in ("stable", "preview"):
        raise ValueError("无效更新通道")
    if channel == "stable":
        release = json.loads(downloads.download(API, proxy, stop))
        if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
            raise ValueError("无法识别稳定版版本号")
        candidates = [release]
    else:
        releases = json.loads(downloads.download(RELEASES, proxy, stop))
        if not isinstance(releases, list):
            raise ValueError("无法读取预览版列表")
        candidates = [item for item in releases if isinstance(item, dict)
                      and not item.get("draft") and _VERSION.fullmatch(str(item.get("tag_name") or ""))]
        if not candidates:
            raise ValueError("没有可用的预览版")
    # The first publication of 1.2 used the label v1.2.1. Keep its old links valid.
    if any(c.get('tag_name')=='v1.2' for c in candidates):
        candidates=[c for c in candidates if c.get('tag_name')!='v1.2.1']
    release = max(candidates, key=lambda item: version_key(item["tag_name"]))
    tag = release.get("tag_name", "")
    target = version_key(tag)
    if channel == "stable" and is_prerelease(tag):
        raise ValueError("稳定版通道收到预览版")
    newer = target > version_key(VERSION) and not (VERSION=='1.2' and tag=='v1.2.1')
    return tag, newer, str(release.get("body") or "")[:4000]


def get_asset(tag, portable, proxy, stop, folder):
    version_key(tag)
    release = json.loads(downloads.download(TAG_API.format(quote(tag, safe="")), proxy, stop))
    if (not isinstance(release, dict) or release.get("tag_name") != tag or release.get("draft")
            or bool(release.get("prerelease")) != is_prerelease(tag)):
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
        self.recovered = ''
        try:
            self._ensure()
        except sqlite3.DatabaseError:
            self.recovered = self._quarantine()
            self._ensure()

    def _ensure(self):
        with closing(self.connect()) as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS batches(
                    id INTEGER PRIMARY KEY, token TEXT UNIQUE, stamp TEXT,
                    network TEXT, host TEXT, mode TEXT, payload TEXT,
                    count INTEGER, valid INTEGER);
                CREATE INDEX IF NOT EXISTS recent ON batches(network,stamp DESC);
                CREATE TABLE IF NOT EXISTS node_runs(
                    id INTEGER PRIMARY KEY, token TEXT UNIQUE, stamp TEXT,
                    network TEXT, services TEXT, payload TEXT,
                    count INTEGER, succeeded INTEGER);
                CREATE INDEX IF NOT EXISTS node_recent ON node_runs(network,stamp DESC);
                PRAGMA user_version=2;
            """)

    def _quarantine(self):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        for index in range(100):
            suffix = '' if index == 0 else f'-{index}'
            target = self.file.with_name(f'{self.file.name}.corrupt-{stamp}{suffix}')
            if target.exists():
                continue
            moved = []
            for extension in ('', '-wal', '-shm', '-journal'):
                source = self.file.with_name(self.file.name + extension)
                destination = target.with_name(target.name + extension)
                if source.exists():
                    os.replace(source, destination)
                    moved.append(str(destination))
            if moved:
                return moved[0]
        return ''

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

    def save_nodes(self, run_id, network, rows, services):
        """Store sanitized node results only; raw share links and templates never enter SQLite."""
        cleaned = [[str(value) for value in list(row)[:10]] for row in rows]
        cleaned = [row + [''] * (10 - len(row)) for row in cleaned]
        order = [name for name in services if isinstance(name, str)]
        payload = json.dumps(dict(rows=cleaned, services=order), ensure_ascii=False)
        stamp = datetime.now().isoformat(timespec="microseconds")
        succeeded = sum(1 for row in cleaned if row[6] == '成功')
        with closing(self.connect()) as con, con:
            return con.execute(
                "INSERT OR IGNORE INTO node_runs VALUES(NULL,?,?,?,?,?,?,?)",
                (str(run_id), stamp, network or '默认网络', json.dumps(order, ensure_ascii=False),
                 payload, len(cleaned), succeeded)).rowcount

    def node_history(self, network=None):
        sql = "SELECT id,stamp,network,services,count,succeeded FROM node_runs"
        args = ()
        if network:
            sql += " WHERE network=?"
            args = (network,)
        with closing(self.connect()) as con:
            rows = con.execute(sql + " ORDER BY stamp DESC,id DESC", args).fetchall()
        result = []
        for key, stamp, profile, services, count, succeeded in rows:
            try:
                names = json.loads(services)
                label = '、'.join(str(name) for name in names if name) or '仅出口查询'
            except (TypeError, ValueError):
                label = '仅出口查询'
            result.append((key, stamp, profile, label, '节点检测', count, succeeded))
        return result

    def load_nodes(self, key):
        with closing(self.connect()) as con:
            row = con.execute(
                "SELECT payload,network,services,stamp FROM node_runs WHERE id=?", (key,)).fetchone()
        if not row:
            raise ValueError('节点历史不存在')
        payload, network, services, stamp = row
        try:
            data = json.loads(payload)
            rows = data['rows']
            if not isinstance(rows, list) or any(not isinstance(item, list) for item in rows):
                raise ValueError
            return dict(rows=[[str(value) for value in item[:10]] for item in rows],
                        services=json.loads(services), network=network, stamp=stamp)
        except (TypeError, ValueError, KeyError):
            raise ValueError('节点历史已损坏，无法打开') from None

