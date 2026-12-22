import hashlib
import io
import unittest
from unittest.mock import patch
import updater


class UpdateTests(unittest.TestCase):
    def metadata(self,body=b"test installer"):
        tag="v5.0.3"
        name="Kestrel-Setup-5.0.3.exe"
        return {"tag_name":tag,"draft":False,"prerelease":False,"assets":[{
            "name":name,"state":"uploaded","size":len(body),
            "digest":"sha256:"+hashlib.sha256(body).hexdigest(),
            "browser_download_url":f"https://github.com/{updater.REPO}/releases/download/{tag}/{name}"}]}

    def test_verified_installer(self):
        body=b"test installer"
        release=updater.select_release(self.metadata(body))
        with patch("updater.urlopen",return_value=io.BytesIO(body)):
            installer=updater.download(release)
        try:
            self.assertEqual(installer.read_bytes(),body)
        finally:
            installer.unlink()
            installer.parent.rmdir()

    def test_corrupt_installer(self):
        release=updater.select_release(self.metadata())
        for body in (b"test installee",b"short",b"oversized body exceeding size"):
            with patch("updater.urlopen",return_value=io.BytesIO(body)):
                with self.assertRaises(ValueError):
                    updater.download(release)

    def test_missing_or_invalid_metadata(self):
        for key,value in (("digest",None),("state","new"),("size",0),("browser_download_url","https://example.org/setup.exe")):
            data=self.metadata()
            data["assets"][0][key]=value
            with self.assertRaises(ValueError):
                updater.select_release(data)

    def test_latest_or_older(self):
        for tag in ("v5.0.2","v5.0.1"):
            self.assertIsNone(updater.select_release({"tag_name":tag}))
        data=self.metadata()
        data["prerelease"]=True
        with self.assertRaises(ValueError):
            updater.select_release(data)
