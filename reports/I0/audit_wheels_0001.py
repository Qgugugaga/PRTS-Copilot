"""DEP-I0-001 approved wheel fetch/static audit. Never imports downloaded code."""
import argparse, base64, csv, hashlib, io, json, re, stat, urllib.request, zipfile
from email.parser import Parser
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache/i0-deps/DEP-I0-001"
REPORT = ROOT / "reports/I0/wheel-audit-0001.json"

class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def check_url(url):
    u = urlsplit(url)
    if u.scheme != "https" or u.hostname != "files.pythonhosted.org":
        raise ValueError("Unapproved download host")

def run(download):
    plan = json.loads((ROOT / "reports/I0/dependency-metadata-0002.json").read_text(encoding="utf-8"))
    CACHE.mkdir(parents=True, exist_ok=True)
    licenses = CACHE / "audit-licenses-v2"
    licenses.mkdir(exist_ok=True)
    results = {"date": "2026-11-27", "authorization": "DEP-I0-001 user: 批准下载",
               "mode": "static_only", "packages": [], "errors": [], "installed": False}
    total_expanded = 0
    license_bytes = 0
    try:
        for name, item in plan["packages"].items():
            filename = item["filename"]
            if Path(filename).name != filename or not filename.endswith(".whl"):
                raise ValueError("Unsafe filename")
            target = CACHE / filename
            if not target.exists():
                if not download:
                    raise FileNotFoundError(target)
                check_url(item["url"])
                partial = target.with_suffix(".whl.partial")
                count = 0
                with urllib.request.build_opener(Redirect()).open(item["url"], timeout=30) as response:
                    check_url(response.url)
                    with partial.open("xb") as out:
                        while block := response.read(1024 * 1024):
                            count += len(block)
                            if count > item["bytes"]:
                                raise ValueError("Download exceeds approved size")
                            out.write(block)
                with partial.open("rb") as saved:
                    saved_hash = hashlib.file_digest(saved, "sha256").hexdigest()
                if count != item["bytes"] or saved_hash != item["sha256"]:
                    raise ValueError("Downloaded size/hash mismatch: " + name)
                partial.rename(target)
            with target.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            if target.stat().st_size != item["bytes"] or digest != item["sha256"]:
                raise ValueError("Existing cache mismatch: " + name)
            rec = {"name": name, "version": item["version"], "filename": filename,
                   "bytes": item["bytes"], "sha256": digest, "licenses": [], "models": [],
                   "native_files": [], "pth_files": [], "record_errors": []}
            with zipfile.ZipFile(target) as z:
                entries = z.infolist()
                total_expanded += sum(i.file_size for i in entries)
                if total_expanded > 1024**3:
                    raise ValueError("Expanded size exceeds 1GiB")
                names = [i.filename for i in entries]
                if len(names) != len(set(names)):
                    raise ValueError("Duplicate ZIP member")
                for i in entries:
                    p = PurePosixPath(i.filename)
                    if p.is_absolute() or ".." in p.parts or "\\" in i.filename or ":" in i.filename or stat.S_ISLNK(i.external_attr >> 16):
                        raise ValueError("Unsafe ZIP path")
                records = [n for n in names if n.endswith(".dist-info/RECORD")]
                metas = [n for n in names if n.endswith(".dist-info/METADATA")]
                if len(records) != 1 or len(metas) != 1:
                    raise ValueError("Missing/ambiguous wheel metadata")
                index = {r[0]: r[1:] for r in csv.reader(io.StringIO(z.read(records[0]).decode("utf-8")))}
                metadata = Parser().parsestr(z.read(metas[0]).decode("utf-8"))
                rec["metadata_name"] = metadata["Name"]
                rec["metadata_version"] = metadata["Version"]
                rec["requires_python"] = metadata["Requires-Python"]
                rec["requires_dist"] = metadata.get_all("Requires-Dist", [])
                rec["license_expression"] = metadata["License-Expression"]
                rec["expanded_bytes"] = sum(i.file_size for i in entries)
                rec["file_count"] = len(entries)
                for i in entries:
                    if i.is_dir():
                        continue
                    h = hashlib.sha256()
                    with z.open(i) as f:
                        while chunk := f.read(1024 * 1024):
                            h.update(chunk)
                    encoded = base64.urlsafe_b64encode(h.digest()).rstrip(b"=").decode()
                    record = index.get(i.filename)
                    if i.filename != records[0] and (not record or record[0] != "sha256=" + encoded or record[1] != str(i.file_size)):
                        rec["record_errors"].append(i.filename)
                    lower = i.filename.lower()
                    if lower.endswith((".dll", ".pyd", ".so", ".exe")):
                        rec["native_files"].append(i.filename)
                    if lower.endswith(".pth"):
                        rec["pth_files"].append(i.filename)
                    if lower.endswith((".onnx", ".pdmodel", ".pth", ".ttf")) or "keys" in lower:
                        rec["models"].append({"path": i.filename, "bytes": i.file_size, "sha256": h.hexdigest()})
                    if re.match(r"(?:licen[cs]e|notice|copying|copyright|thirdpartynotices|model_licenses)(?:[._-]|$)", PurePosixPath(lower).name):
                        if i.file_size > 3 * 1024**2:
                            raise ValueError("License file too large")
                        license_bytes += i.file_size
                        if license_bytes > 10 * 1024**2:
                            raise ValueError("License output limit exceeded")
                        dest = licenses / (name + "-" + str(len(rec["licenses"])) + ".txt")
                        data = z.read(i)
                        if not dest.exists():
                            dest.write_bytes(data)
                        elif dest.read_bytes() != data:
                            raise ValueError("License cache mismatch")
                        rec["licenses"].append({"member": i.filename, "local": dest.relative_to(ROOT).as_posix(), "sha256": h.hexdigest()})
                rec["record_crc_status"] = "Pass" if not rec["record_errors"] else "Fail"
            results["packages"].append(rec)
            REPORT.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(name + ": verified, static audit complete", flush=True)
    except Exception as exc:
        results["errors"].append(str(exc))
        raise
    finally:
        results["total_expanded_bytes"] = total_expanded
        results["license_output_bytes"] = license_bytes
        REPORT.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true", help="requires explicit DEP-I0-001 download authorization")
    run(ap.parse_args().download)
