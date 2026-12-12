"""本机只读证据视图。仅装载调用者指定的快照，不连接设备或外部服务。"""
from __future__ import annotations

import argparse
import ipaddress
import json
import mimetypes
from pathlib import Path, PurePosixPath
import re
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .kernel import verify
from .kernel.util import sha256_bytes

ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


class WorkbenchError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def read_json(path: Path, maximum: int = 1048576):
    with path.open("rb") as handle:
        raw = handle.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError("JSON file exceeds size limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)


def inside(root: Path, relative: str) -> Path:
    """Reject traversal and symlink escapes before any file read or open action."""
    if not isinstance(relative, str) or not relative or "\\" in relative or "\x00" in relative:
        raise WorkbenchError(400, "invalid_path", "路径无效。")
    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts:
        raise WorkbenchError(403, "path_forbidden", "不能访问工作台范围之外的路径。")
    try:
        resolved = (root / path).resolve()
        resolved.relative_to(root.resolve())
    except (ValueError, OSError, RuntimeError):
        raise WorkbenchError(403, "path_forbidden", "不能访问工作台范围之外的路径。") from None
    return resolved


class Workbench:
    def __init__(self, repo_root: Path):
        self.repo_root = repo_root.resolve()
        self.web_root = self.repo_root / "workbench" / "web"

    def catalog(self):
        try:
            data = read_json(self.web_root / "workbench.json")
            if not isinstance(data, dict):
                raise ValueError("catalog must be an object")
            for group in ("projects", "documents"):
                entries = data.get(group, [])
                if not isinstance(entries, list):
                    raise ValueError("catalog group must be a list")
                ids = set()
                for item in entries:
                    if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                        raise ValueError("catalog item needs an id")
                    if not ID_PATTERN.fullmatch(item["id"]) or item["id"] in ids:
                        raise ValueError("invalid or duplicate id")
                    ids.add(item["id"])
                    if group == "documents" and not isinstance(item.get("path"), str):
                        raise ValueError("document needs a path")
            return data
        except (OSError, ValueError, UnicodeError):
            raise WorkbenchError(500, "catalog_unavailable", "无法读取工作台项目数据，请检查 workbench.json。") from None

    def view(self):
        """旧快照可能保留全局 PASS。只修正展示，不改变清单、决策或磁盘内容。"""
        data = self.catalog()
        traces = data.get("verify")
        for project in data.get("projects", []):
            pid = project["id"]
            try:
                verify.check_report_summary(project, (data.get("home") or {}).get("deliverables"))
                if not isinstance(traces, dict) or pid not in traces:
                    continue
                records = project.get("checks", {}).get("receipts", {})
                verify.apply_receipts(traces[pid], records)
            except (KeyError, TypeError, AttributeError):
                # 旧文件的单条追溯结构不全时仍可查看其他项目和原始回执。
                if isinstance(traces, dict) and pid in traces:
                    traces[pid] = {"entries": [], "error": "invalid_trace"}
        return data

    def document(self, key):
        item = next((d for d in self.catalog().get("documents", []) if d["id"] == key), None)
        if item is None:
            raise WorkbenchError(404, "unknown_document", "文档不在工作台清单中。")
        path = inside(self.repo_root, item["path"])
        if not path.is_file():
            raise WorkbenchError(404, "document_unavailable", "文档当前不可用。")
        return path, str(item.get("name") or path.name)


class WorkbenchServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, app):
        self.app = app
        address = (loopback_host(address[0]), address[1])
        if ":" in address[0]:
            self.address_family = socket.AF_INET6
        super().__init__(address, WorkbenchHandler)
        bound_host, port = self.server_address[:2]
        hosts = {bound_host, "localhost"}
        self.allowed_hosts = {f"[{h}]:{port}" if ":" in h else f"{h}:{port}" for h in hosts}
        if port == 80:
            self.allowed_hosts.update(hosts)


class WorkbenchHandler(BaseHTTPRequestHandler):
    server_version = "MakerLabWorkbench"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def log_message(self, format, *args):
        # Do not log note text, license material, or request headers.
        pass

    def guard(self):
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or hosts[0].lower() not in self.server.allowed_hosts:
            raise WorkbenchError(403, "invalid_host", "只允许通过本机工作台地址访问。")
        origins = self.headers.get_all("Origin", [])
        expected = "http://" + hosts[0].lower()
        if len(origins) > 1 or (origins and origins[0].lower() != expected):
            raise WorkbenchError(403, "invalid_origin", "请求来源与工作台地址不一致。")
        if self.headers.get("Sec-Fetch-Site", "") == "cross-site":
            raise WorkbenchError(403, "cross_site_request", "不接受外部网站发来的操作。")

    def route(self):
        parsed = urlsplit(self.path)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith("/"):
            raise WorkbenchError(400, "invalid_url", "请求地址无效。")
        try:
            path = unquote(parsed.path, errors="strict")
        except UnicodeError:
            raise WorkbenchError(400, "invalid_url", "请求地址编码无效。") from None
        if "\\" in path or "\x00" in path or ".." in PurePosixPath(path).parts:
            raise WorkbenchError(403, "path_forbidden", "不接受目录越界请求。")
        return path

    def common_headers(self, *, document=False):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "sandbox; default-src 'none'; frame-ancestors 'none'" if document else "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")

    def send_json(self, status, payload, *, head=False):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.common_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if not head:
            self.wfile.write(data)

    def fail(self, error, *, head=False):
        self.send_json(error.status, {"error": {"code": error.code, "message": error.message}}, head=head)

    def file_response(self, path, *, document=False, name=None, head=False):
        try:
            data = path.read_bytes()
        except OSError:
            raise WorkbenchError(404, "file_unavailable", "文件当前不可用。") from None
        if document:
            # 从同一缓冲区核对并返回。未指定摘要的旧资料入口仍按原合同读取。
            versions = parse_qs(urlsplit(self.path).query, keep_blank_values=True).get("sha256")
            if versions is not None:
                if len(versions) != 1 or not re.fullmatch(r"[a-f0-9]{64}", versions[0]):
                    raise WorkbenchError(400, "invalid_digest", "请从项目页重新选择资料。")
                if sha256_bytes(data) != versions[0]:
                    raise WorkbenchError(409, "document_changed", "资料已变化。请重建工作台视图后重新选择。")
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        textual = path.suffix.lower() in (".md", ".txt", ".json", ".csv", ".yaml", ".yml", ".toml", ".log") or kind.startswith("text/")
        if document:
            kind = "text/plain; charset=utf-8" if textual else "application/octet-stream"
        self.send_response(200)
        self.common_headers(document=document)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        if document:
            disposition = "inline" if textual else "attachment"
            suffix = path.suffix if re.fullmatch(r"\.[A-Za-z0-9]+", path.suffix) else ""
            self.send_header("Content-Disposition", f"{disposition}; filename=\"document{suffix}\"; filename*=UTF-8''{quote(name or path.name, safe='')}")
        self.end_headers()
        if not head:
            self.wfile.write(data)

    def get(self, *, head=False):
        try:
            self.guard()
            path = self.route()
            if path == "/api/workbench" and not head:
                self.send_json(200, self.server.app.view())
            elif path.startswith("/api/"):
                raise WorkbenchError(404, "unknown_endpoint", "接口不存在。")
            elif path.startswith("/documents/"):
                key = path[len("/documents/"):]
                if not ID_PATTERN.fullmatch(key):
                    raise WorkbenchError(404, "unknown_document", "文档不在工作台清单中。")
                file, name = self.server.app.document(key)
                self.file_response(file, document=True, name=name, head=head)
            else:
                if path not in ("/", "/verify.html", "/project.html", "/app.js", "/styles.css"):
                    raise WorkbenchError(404, "file_unavailable", "页面或文件不存在。")
                file = inside(self.server.app.web_root, "verify.html" if path == "/" else path.lstrip("/"))
                if not file.is_file():
                    raise WorkbenchError(404, "file_unavailable", "页面或文件不存在。")
                self.file_response(file, head=head)
        except WorkbenchError as error:
            self.fail(error, head=head)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        self.get()

    def do_HEAD(self):
        self.get(head=True)


def loopback_host(value):
    if value == "localhost":
        return "127.0.0.1"
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        raise argparse.ArgumentTypeError("host 只能是 localhost 或回环 IP 地址") from None
    if not address.is_loopback:
        raise argparse.ArgumentTypeError("工作台只能监听回环地址，不能开放局域网或公网")
    return str(address)
