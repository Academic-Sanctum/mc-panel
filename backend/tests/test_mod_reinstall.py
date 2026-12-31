"""Regression coverage for matching and replacing installed mod JARs."""

import asyncio
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import httpx
from fastapi import HTTPException

from app import jar_cache, jobs, mod_reinstall
from app.routers import mods


def write_jar(path, content):
    with zipfile.ZipFile(path, "w") as jar:
        jar.writestr("content.txt", content)
    return path


class ModReinstallTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(temp)
        self.directory = self.root / "server" / "mods"
        self.directory.mkdir(parents=True)
        self.old = write_jar(self.directory / "mod.jar.disabled", "old")
        self.local = write_jar(self.directory / "local.jar", "local")
        self.sha1 = jar_cache.compute(self.old)
        self.fingerprint = mod_reinstall._curseforge_fingerprint(self.old)

    def transport(self, handler):
        return patch.object(mod_reinstall.net, "client", side_effect=lambda **kwargs: httpx.AsyncClient(
            transport=httpx.MockTransport(handler), **kwargs,
        ))

    async def test_update_checks_are_read_only_and_keep_each_file(self):
        copy = self.directory / "copy.jar"
        shutil.copyfile(self.old, copy)
        original = {"id": "v1", "project_id": "demo", "date_published": "2026-01-01T10:00:00Z"}
        latest = {"id": "v2", "project_id": "demo", "date_published": "2026-01-02T10:00:00Z",
                  "version_number": "2.0", "loaders": ["fabric"], "game_versions": ["1.21.8"],
                  "files": [{"filename": "v2.jar", "url": "https://cdn.modrinth.com/v2.jar",
                             "hashes": {"sha1": "1" * 40}, "size": 100}]}
        def respond(request):
            data = json.loads(request.content)
            self.assertEqual(data["hashes"].count(self.sha1), 1)
            if request.url.path.endswith("/update"):
                self.assertEqual(data["game_versions"], ["1.21.8"])
                self.assertEqual(data["loaders"], ["fabric"])
                return httpx.Response(200, json={self.sha1: latest})
            return httpx.Response(200, json={self.sha1: original})

        before = mod_reinstall.snapshot(self.directory)
        server = Mock(server_type="fabric", mc_version="1.21.8", protected=True)
        with (self.transport(respond), patch.dict(os.environ, {"MCPANEL_CURSEFORGE_API_KEY": ""}),
              patch.object(mods, "_get_server", return_value=server),
              patch.object(mods.mcdr_manager, "instance_dir", return_value=self.root),
              patch.object(mods.mcdr_manager, "get_status", return_value="running")):
            rows = (await mods.check_mod_updates(1, db=Mock()))["rows"]
            by_name = {row["file_name"]: row for row in rows}
            self.assertEqual(by_name["local.jar"]["status"], "unchecked")
            for name in (self.old.name, copy.name):
                self.assertEqual(by_name[name]["status"], "available")
                self.assertEqual(by_name[name]["version_id"], "v2")
            with self.assertRaises(HTTPException):
                mods._installed_version_target(server, self.old.name)
            server.protected = False
            with self.assertRaises(HTTPException):
                mods._installed_version_target(server, self.old.name)
        self.assertEqual(mod_reinstall.snapshot(self.directory), before)
        row = mod_reinstall._read_rows(self.directory)[0]
        for change, status in [
            ({"id": "v1"}, "current"),
            ({"date_published": "2026-01-01T17:00:00+08:00"}, "current"),
            ({"date_published": ""}, "unknown"),
            ({"project_id": "other"}, "unknown"), ({"loaders": ["forge"]}, "missing"),
            ({"game_versions": ["1.20"]}, "missing"),
        ]:
            self.assertEqual(mod_reinstall._modrinth_update(
                row, original, latest | change, "1.21.8", "fabric").status, status)

    async def test_update_outage_never_claims_current_and_velocity_reads_plugins(self):
        server = Mock(server_type="velocity", mc_version="", protected=False)
        plugins = self.root / "server" / "plugins"
        plugins.mkdir()
        write_jar(plugins / "proxy.jar", "proxy")
        def respond(request):
            if request.url.path.endswith("/update"):
                self.assertEqual(json.loads(request.content)["loaders"], ["velocity"])
            return httpx.Response(503)
        with (self.transport(respond), patch.object(mods, "_get_server", return_value=server),
              patch.object(mods.mcdr_manager, "instance_dir", return_value=self.root)):
            rows = (await mods.check_mod_updates(1, db=Mock()))["rows"]
        self.assertEqual([(row["file_name"], row["status"]) for row in rows], [("proxy.jar", "lookup_failed")])

    async def test_update_check_rejects_changed_directory(self):
        server = Mock(server_type="forge", mc_version="1.21.8")
        async def query(*args):
            self.old.unlink()
            return []
        with (patch.object(mods, "_get_server", return_value=server),
              patch.object(mods.mcdr_manager, "instance_dir", return_value=self.root),
              patch.object(mod_reinstall, "check_updates", side_effect=query)):
            with self.assertRaises(HTTPException) as err:
                await mods.check_mod_updates(1, db=Mock())
        self.assertEqual(err.exception.status_code, 409)

    async def test_update_check_curseforge_requires_matching_loader_and_newer_date(self):
        def respond(request):
            if request.url.path.startswith("/v2/"):
                return httpx.Response(200, json={})
            if request.url.path.endswith("/fingerprints/432"):
                return httpx.Response(200, json={"data": {"exactMatches": [{"file": {
                    "id": 10, "fileDate": "2026-06-01", "fileFingerprint": self.fingerprint,
                    "modId": 12, "hashes": [{"algo": 1, "value": self.sha1}],
                }}]}})
            new = {"id": 11, "modId": 12, "fileDate": "2026-08-01", "displayName": "2.0",
                   "fileName": "demo.jar", "fileLength": 400, "downloadUrl": "https://edge.forgecdn.net/demo.jar",
                   "gameVersions": ["1.21.8", "Forge"], "hashes": [{"algo": 1, "value": "b" * 40}]}
            wrong_loader = new | {"id": 12, "gameVersions": ["1.21.8", "NeoForge"], "fileDate": "2026-08-02"}
            return httpx.Response(200, json={"data": [wrong_loader, new]})

        with self.transport(respond), patch.dict(os.environ, {"MCPANEL_CURSEFORGE_API_KEY": "test"}):
            _, update = await mod_reinstall.check_updates(self.directory, "1.21.8", "forge")
        self.assertEqual((update["status"], update["source"], update["version_id"]), ("available", "CurseForge", "11"))

    async def test_modrinth_target_and_unconfigured_curseforge(self):
        def respond(request):
            if request.url.path == "/v2/version_files":
                return httpx.Response(200, json={self.sha1: {"project_id": "mod"}})
            self.assertEqual(request.url.path, "/v2/version_files/update")
            self.assertIn(b'"1.21.8"', request.content)
            self.assertIn(b'"fabric"', request.content)
            return httpx.Response(200, json={self.sha1: {
                "version_number": "2", "game_versions": ["1.21.8"], "loaders": ["fabric"],
                "files": [{"primary": True, "filename": "mod-v2.jar", "url": "https://cdn.modrinth.com/test",
                           "hashes": {"sha1": "a" * 40}, "size": 40}],
            }})

        before = mod_reinstall.snapshot(self.directory)
        with self.transport(respond), patch.dict(os.environ, {"MCPANEL_CURSEFORGE_API_KEY": ""}):
            local, mod = await mod_reinstall.inspect(self.directory, "1.21.8", "fabric")
        self.assertEqual((mod.status, mod.source, mod.candidate.version), ("available", "Modrinth", "2"))
        self.assertEqual(local.status, "unchecked")
        self.assertEqual(mod_reinstall.snapshot(self.directory), before)

    async def test_curseforge_fingerprints_and_downloadable_forge_file(self):
        def respond(request):
            path = request.url.path
            if path.startswith("/v2/"):
                return httpx.Response(200, json={})
            self.assertEqual(request.headers["x-api-key"], "test")
            if path == "/v1/fingerprints/432":
                self.assertIn(str(self.fingerprint).encode(), request.content)
                return httpx.Response(200, json={"data": {"exactMatches": [{"file": {
                    "fileFingerprint": self.fingerprint, "modId": 42, "hashes": [{"algo": 1, "value": self.sha1}],
                }}]}})
            self.assertEqual(path, "/v1/mods/42/files")
            self.assertEqual(request.url.params["modLoaderType"], "1")
            self.assertEqual(request.url.params["gameVersion"], "1.21.8")
            return httpx.Response(200, json={"data": [{
                "gameVersions": ["1.21.8", "Forge"], "fileDate": "2025-08-01", "displayName": "Forge 2",
                "fileName": "mod-v2.jar", "downloadUrl": "https://edge.forgecdn.net/test",
                "hashes": [{"algo": 1, "value": "c" * 40}], "fileLength": 100,
            }]})

        with self.transport(respond), patch.dict(os.environ, {"MCPANEL_CURSEFORGE_API_KEY": "test"}):
            local, mod = await mod_reinstall.inspect(self.directory, "1.21.8", "forge")
        self.assertEqual((mod.status, mod.source, mod.candidate.version), ("available", "CurseForge", "Forge 2"))
        self.assertEqual(local.status, "unknown")

    async def test_installed_versions_list_only_alternate_compatible_modrinth_files(self):
        def version(version_id, loader, digest):
            return {"id": version_id, "version_number": version_id, "game_versions": ["1.21.8"], "loaders": [loader],
                    "files": [{"filename": f"{version_id}.jar", "url": "https://cdn.modrinth.com/test",
                               "hashes": {"sha1": digest}, "size": 40}]}

        def respond(request):
            if request.url.path == "/v2/version_files":
                self.assertIn(self.sha1.encode(), request.content)
                return httpx.Response(200, json={self.sha1: {"project_id": "mod"}})
            self.assertEqual(request.url.path, "/v2/project/mod/version")
            self.assertEqual(request.url.params["game_versions"], '["1.21.8"]')
            self.assertEqual(request.url.params["loaders"], '["fabric"]')
            return httpx.Response(200, json=[version("same", "fabric", self.sha1), version("older", "fabric", "a" * 40),
                                             version("forge-only", "forge", "b" * 40)])

        with self.transport(respond):
            source, choices = await mod_reinstall.compatible_choices(self.old, self.sha1, "1.21.8", "fabric")
        self.assertEqual(source, "Modrinth")
        self.assertEqual([choice.candidate.filename for choice in choices], ["older.jar"])

    def test_change_version_keeps_old_file_on_collision_and_preserves_disabled_state(self):
        staged = write_jar(self.root / "new.jar", "replacement")
        target = write_jar(self.directory / "new.jar.disabled", "occupied")
        original = self.old.read_bytes()
        occupied = target.read_bytes()
        with self.assertRaises(FileExistsError):
            mod_reinstall.replace_installed_version(self.old, staged)
        self.assertEqual(self.old.read_bytes(), original)
        self.assertEqual(target.read_bytes(), occupied)
        target.unlink()
        self.assertEqual(mod_reinstall.replace_installed_version(self.old, staged), target.name)
        self.assertFalse(self.old.exists())
        self.assertEqual(target.read_bytes(), staged.read_bytes())

    async def test_modrinth_outage_is_distinct_from_no_match(self):
        def respond(request):
            return httpx.Response(503 if request.url.host == "api.modrinth.com" else 200,
                                  json={"data": {"exactMatches": []}})

        with self.transport(respond), patch.dict(os.environ, {"MCPANEL_CURSEFORGE_API_KEY": "test"}):
            rows = await mod_reinstall.inspect(self.directory, "1.21.8", "fabric")
        self.assertEqual([row.status for row in rows], ["lookup_failed", "lookup_failed"])

    async def test_replace_preserves_disabled_state_and_retains_unknown_old_jar(self):
        staged = write_jar(self.root / "mod-new.jar", "replacement")
        local, mod = mod_reinstall._read_rows(self.directory)
        result = mod_reinstall.apply(self.directory, mod, staged, selected=True)
        self.assertEqual((result.status, result.current), ("installed", "mod-new.jar.disabled"))
        self.assertEqual((self.directory / result.current).read_bytes(), staged.read_bytes())
        self.assertFalse(self.old.exists())
        local_content = self.local.read_bytes()
        disabled = mod_reinstall.apply(self.directory, local, None, selected=False)
        self.assertEqual(disabled.status, "unknown")
        self.assertEqual((self.directory / disabled.current).read_bytes(), local_content)
        self.assertFalse(self.local.exists())

    async def test_target_collision_leaves_both_originals_intact(self):
        original = self.local.read_bytes()
        existing = write_jar(self.directory / "replacement.jar", "do not overwrite").read_bytes()
        staged = write_jar(self.root / "replacement.jar", "download")
        row = next(row for row in mod_reinstall._read_rows(self.directory) if row.original == self.local.name)
        result = mod_reinstall.apply(self.directory, row, staged, selected=True)
        self.assertEqual(result.status, "install_failed")
        self.assertEqual((self.directory / result.current).read_bytes(), original)
        self.assertEqual((self.directory / staged.name).read_bytes(), existing)

    async def test_same_verified_target_combines_active_disabled_and_older_copies(self):
        active = write_jar(self.directory / "mod-1.21.8.jar", "target")
        duplicate = self.directory / (active.name + ".disabled")
        shutil.copyfile(active, duplicate)
        candidate = mod_reinstall.Candidate("2", active.name, "", jar_cache.compute(active), active.stat().st_size)

        async def resolve(_directory, rows, _version, _loader):
            return [mod_reinstall.replace(row, status="available", candidate=candidate)
                    if row.original != self.local.name else row for row in rows]

        with patch.object(mod_reinstall, "resolve", side_effect=resolve):
            local, row = await mod_reinstall.inspect(self.directory, "1.21.8", "fabric")
        self.assertEqual(local.original, self.local.name)
        self.assertEqual(row.original, active.name)
        self.assertEqual(set(row.duplicates), {duplicate.name, self.old.name})
        self.assertEqual(row.public()["duplicate_count"], 2)
        self.assertEqual(mod_reinstall.installed_target(self.directory, row), active)
        result = mod_reinstall.apply(self.directory, row, None, selected=True)
        self.assertEqual((result.status, result.current, result.detail), ("installed", active.name, "已合并 3 份同一模组"))
        self.assertEqual({path.name for path in self.directory.iterdir()}, {self.local.name, active.name})
        self.assertEqual(jar_cache.compute(active), candidate.sha1)

    async def test_shared_target_stays_enabled_if_any_input_was_enabled(self):
        old_enabled = write_jar(self.directory / "older.jar", "old enabled")
        staged = write_jar(self.root / "available.jar", "replacement")
        only_disabled_target = self.directory / (staged.name + ".disabled")
        shutil.copyfile(staged, only_disabled_target)
        candidate = mod_reinstall.Candidate("2", staged.name, "", jar_cache.compute(staged), staged.stat().st_size)

        async def resolve(_directory, rows, _version, _loader):
            return [mod_reinstall.replace(row, status="available", candidate=candidate)
                    if row.original != self.local.name else row for row in rows]

        with patch.object(mod_reinstall, "resolve", side_effect=resolve):
            _, row = await mod_reinstall.inspect(self.directory, "1.21.8", "fabric")
        self.assertEqual(row.original, old_enabled.name)
        self.assertTrue(row.enabled)
        result = mod_reinstall.apply(self.directory, row, staged, selected=True)
        self.assertEqual(result.status, "installed")
        self.assertEqual({path.name for path in self.directory.iterdir()}, {self.local.name, staged.name})

    async def test_task_aborts_if_files_change_while_preparing_downloads(self):
        row = next(row for row in mod_reinstall._read_rows(self.directory) if row.original == self.old.name)
        row = mod_reinstall.replace(row, status="available", candidate=mod_reinstall.Candidate("2", "new.jar", "", "", 0))
        plan = mods.ReinstallPlan(73, ("1.21.8", "fabric", "loader", "test"), mod_reinstall.snapshot(self.directory), [row], 0)

        async def download(_row, _directory):
            self.local.write_bytes(b"changed while downloading")
            return write_jar(self.root / "new.jar", "download")

        job_id = jobs.create()
        with (patch.object(mods, "_get_server"), patch.object(mods, "SessionLocal"),
              patch.object(mods, "_verify_reinstall_target", return_value="stopped"),
              patch.object(mods.mcdr_manager, "lifecycle_lock", return_value=asyncio.Lock()),
              patch.object(mod_reinstall, "download", new=AsyncMock(side_effect=download))):
            await mods._run_reinstall(plan, job_id, {row.original}, False, self.directory)
        self.assertEqual(jobs.get(job_id)["status"], "error")
        self.assertFalse((self.directory / "new.jar.disabled").exists())
        self.assertTrue(self.old.exists())

    def test_install_rejects_protected_and_wrong_loader(self):
        with self.assertRaises(HTTPException) as invalid:
            mods._reinstall_target(type("Server", (), {"protected": False, "server_type": "vanilla"})())
        self.assertEqual(invalid.exception.status_code, 409)
        with self.assertRaises(HTTPException) as protected:
            mods._reinstall_target(type("Server", (), {"protected": True, "server_type": "fabric"})())
        self.assertEqual(protected.exception.status_code, 409)
        self.assertIn("保护", protected.exception.detail)
