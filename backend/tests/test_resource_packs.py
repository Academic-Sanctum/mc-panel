import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_db
from app.deps import get_current_user
from app.models import Server, SystemSettings
from app.routers import resource_packs as packs, servers


def make_zip(metadata, name="pack.mcmeta", extra=None):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr(name, json.dumps({"pack": metadata}))
        z.writestr("assets/minecraft/textures/block/test.png", b"test")
        if extra:
            z.writestr(extra, b"file")
    return data.getvalue()


class ResourcePackTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "resource-packs"
        self.enterContext(patch.object(packs, "LIBRARY", self.root))
        self.actor = SimpleNamespace(role="helper")
        self.settings = SystemSettings(base_url="https://packs.example.org/game/")
        self.server = Server(id=1, name="Fixture", dir_name="fixture", server_type="fabric", protected=False)
        self.db = Mock()
        self.db.get.side_effect = lambda model, pk: self.settings if model is SystemSettings else self.server
        self.properties = self.root.parent / "server.properties"
        self.enterContext(patch.object(servers.manager, "_properties_path", return_value=self.properties))
        self.restart = self.enterContext(patch.object(servers.manager, "mark_needs_restart"))
        app = FastAPI()
        app.include_router(packs.router)
        app.include_router(packs.public_router, prefix="/game/api")
        app.include_router(servers.router)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = self.enterContext(TestClient(app))
        self.content = make_zip({"pack_format": 22, "description": {"text": "§b材质", "extra": [{"text": "包"}]}})

    def upload(self, name, data):
        return self.client.post("/resource-packs/upload", files={"file": (name, data, "application/zip")})

    def test_round_trip_permissions_and_conflicts(self):
        self.assertEqual(self.client.get("/resource-packs").json(), [])
        created = self.upload("春天 #1.zip", self.content)
        self.assertEqual(created.status_code, 201, created.text)
        pack = created.json()
        self.assertEqual(pack["sha1"], hashlib.sha1(self.content).hexdigest())
        self.assertEqual(pack["description"], "材质包")
        self.assertEqual(pack["size"], len(self.content))
        self.assertEqual(pack["pack_format"], "22")
        self.assertEqual(self.client.get("/resource-packs").json(), [pack])
        self.assertEqual(self.upload("春天 #1.ZIP", make_zip({"pack_format": 34})).status_code, 409)
        path = "/resource-packs/春天%20%231.zip"
        self.assertEqual(self.client.get(path + "/download").content, self.content)
        self.actor.role = "user"
        self.assertEqual(self.client.get("/resource-packs").status_code, 403)
        self.assertEqual(self.upload("other.zip", self.content).status_code, 403)
        self.assertEqual(self.client.get(path + "/download").status_code, 403)
        self.assertEqual(self.client.delete(path).status_code, 403)
        self.actor.role = "admin"
        self.assertTrue(self.client.delete(path).json()["ok"])
        self.assertEqual(self.client.get(path + "/download").status_code, 404)
        self.assertEqual(self.client.get("/resource-packs").json(), [])

    def test_modern_format_range(self):
        result = self.upload("new.zip", make_zip({"min_format": [70, 0], "max_format": 80, "description": "New"}))
        self.assertEqual(result.json()["pack_format"], "70.0 – 80")

    def test_direct_link_is_public_and_bound_to_content(self):
        name = "春天 #1.zip"
        pack = self.upload(name, self.content).json()
        url = pack["public_url"]
        self.assertTrue(url.startswith("https://packs.example.org/game/api/resource-packs/public/" + pack["sha1"] + "/"))
        self.assertIn("%20%231.zip", url)
        def forbidden():
            raise AssertionError("public downloads must not use a login or database")
        self.client.app.dependency_overrides[get_current_user] = forbidden
        self.client.app.dependency_overrides[get_db] = forbidden
        result = self.client.get(url)
        self.assertEqual(result.content, self.content)
        self.assertEqual(result.headers["content-type"], "application/zip")
        head = self.client.head(url)
        self.assertEqual(head.status_code, 200)
        self.assertFalse(head.content)
        self.assertEqual(int(head.headers["content-length"]), len(self.content))
        self.assertEqual(self.client.get(url, headers={"Range": "bytes=0-3"}).content, self.content[:4])
        self.assertEqual(self.client.get(url.replace(pack["sha1"], "0" * 40)).status_code, 404)
        (self.root / name).write_bytes(make_zip({"pack_format": 30}))
        self.assertEqual(self.client.get(url).status_code, 404)
        (self.root / name).unlink()
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_resource_target_roundtrip_external_clear_and_protection(self):
        pack = self.upload("pack.zip", self.content).json()
        path = "/servers/1/properties"
        self.properties.write_text("# keep\nmotd=survival\nresource-pack=https\\://old.example/old?a\\=b\n"
                                   "resource-pack-id=stale\nunrelated=keep\n", encoding="utf8")
        self.assertEqual(self.client.patch(path, json={"resource_pack_file":"pack.zip"}).status_code, 403)
        self.actor.role = "admin"
        self.assertEqual(self.client.get(path).json()["properties"]["resource-pack"], "https://old.example/old?a=b")
        result = self.client.patch(path, json={"resource_pack_file":"pack.zip", "properties":{"require-resource-pack":"true"}})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["properties"]["resource-pack"], pack["public_url"])
        self.assertEqual(result.json()["properties"]["resource-pack-sha1"], pack["sha1"])
        self.restart.assert_called_once_with(1)
        result = self.client.patch(path, json={"properties":{"pvp":"false"}})
        self.assertEqual(result.json()["properties"]["resource-pack-sha1"], pack["sha1"])
        external = "https://example.com/pack?x=1&sig=one%20two"
        result = self.client.patch(path, json={"properties":{"resource-pack": external}})
        self.assertEqual(result.json()["properties"]["resource-pack"], external)
        self.assertEqual(result.json()["properties"]["resource-pack-sha1"], "")
        self.assertEqual(result.json()["properties"]["require-resource-pack"], "true")
        result = self.client.patch(path, json={"properties":{"resource-pack":""}})
        self.assertEqual(result.json()["properties"]["resource-pack"], "")
        self.assertEqual(result.json()["properties"]["require-resource-pack"], "false")
        contents = self.properties.read_text(encoding="utf8")
        self.assertIn("unrelated=keep", contents)
        self.assertNotIn("stale", contents)
        for url in ("file:///abc.zip","https://user:password@host/a","http://bad port/", "ftp://test/",
                    "https://example.com/\nserver-port=1", "https://example.com:70000/"):
            self.assertEqual(self.client.patch(path, json={"properties":{"resource-pack":url}}).status_code, 400)
        self.assertEqual(self.client.patch(path, json={"resource_pack_file":"pack.zip",
                                                      "properties":{"resource-pack-sha1":"1"*40}}).status_code, 409)
        for base in ("", "http://localhost:16824", "http://192.168.1.1", "https://user:pass@example.com"):
            self.settings.base_url = base
            self.assertIsNone(self.client.get("/resource-packs", headers={"Host":"spoof.example.com"}).json()[0]["public_url"])
            self.assertEqual(self.client.patch(path, json={"resource_pack_file":"pack.zip"}).status_code, 409)
        self.server.protected = True
        self.assertEqual(self.client.patch(path, json={"properties":{"resource-pack":external}}).status_code, 409)
        self.assertEqual(self.properties.read_text(encoding="utf8"), contents)

    def test_rejects_invalid_packages_and_cleans_partial_files(self):
        for name, content in [
            ("../folder.zip", self.content), ("demo.jar", self.content), ("bad.zip", b"invalid"),
            ("bad.zip", make_zip({})), ("bad.zip", make_zip({"pack_format": 1}, "bad/pack.mcmeta")),
            ("bad.zip", make_zip({"pack_format": 1}, extra="../outside")),
            ("bad.zip", make_zip({"pack_format": False})),
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.upload(name, content).status_code, 400)
        with patch.object(packs, "MAX_BYTES", 4):
            self.assertEqual(self.upload("huge.zip", self.content).status_code, 413)
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertFalse((self.root.parent / "folder.zip").exists())
