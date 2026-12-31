"""Google Drive OAuth 2.0 PKCE + `drive.file` encrypted `.vault` sync adapter using stdlib."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path

from sap.apps.vault.core.exceptions import StorageError
from sap.apps.vault.core.interfaces import RemoteVaultVersion

DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file"
OAUTH_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105
DRIVE_FILES_URL = "https://www.googleapis.com/drive/v3/files"
DRIVE_UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart"


@dataclass(frozen=True, slots=True)
class OAuthPkceRequest:
    """Authorization URL and PKCE verifier generated for loopback OAuth login."""

    authorization_url: str
    code_verifier: str
    state: str
    redirect_uri: str


def build_pkce_auth_request(
    client_id: str,
    redirect_uri: str,
) -> OAuthPkceRequest:
    """Create an OAuth 2.0 PKCE authorization request restricted to `drive.file`."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    state = secrets.token_urlsafe(16)
    query = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": DRIVE_FILE_SCOPE,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
            "access_type": "offline",
        }
    )
    return OAuthPkceRequest(
        authorization_url=f"{OAUTH_AUTH_URL}?{query}",
        code_verifier=verifier,
        state=state,
        redirect_uri=redirect_uri,
    )


class GoogleDriveSyncAdapter:
    """REST adapter for Google Drive `drive.file` encrypted `.vault` backups."""

    def __init__(
        self,
        access_token: str,
        *,
        files_endpoint: str = DRIVE_FILES_URL,
        upload_endpoint: str = DRIVE_UPLOAD_URL,
    ) -> None:
        self._token = access_token
        self._files_url = files_endpoint.rstrip("/")
        self._upload_url = upload_endpoint

    @staticmethod
    def _validate_request_url(url: str) -> None:
        parsed = urllib.parse.urlparse(url)
        scheme = parsed.scheme.lower()
        host = (parsed.hostname or "").lower()
        if scheme == "https":
            return
        if scheme == "http" and host in {"127.0.0.1", "localhost", "::1"}:
            return
        raise StorageError("Rejected unsafe non-HTTPS URL for cloud sync")

    def _request_bytes(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        content_type: str | None = None,
    ) -> bytes:
        self._validate_request_url(url)
        headers: dict[str, str] = {"Authorization": f"Bearer {self._token}"}
        if content_type is not None:
            headers["Content-Type"] = content_type
        req = urllib.request.Request(url, data=body, headers=headers, method=method)  # noqa: S310
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310
                return bytes(resp.read())
        except (urllib.error.URLError, OSError) as exc:
            raise StorageError(f"Google Drive request failed: {exc}") from exc

    def list_remote_versions(self, vault_name: str) -> list[RemoteVaultVersion]:
        """List encrypted backups matching ``vault_name`` ordered newest-first."""
        escaped_name = vault_name.replace("\\", "\\\\").replace("'", "\\'")
        query = urllib.parse.urlencode(
            {
                "q": f"name contains '{escaped_name}' and trashed = false",
                "orderBy": "modifiedTime desc",
                "fields": "files(id,name,modifiedTime,sha256Checksum,size)",
            }
        )
        raw = self._request_bytes("GET", f"{self._files_url}?{query}")
        data = json.loads(raw.decode("utf-8"))
        files = data.get("files", [])
        versions: list[RemoteVaultVersion] = []
        for item in files:
            versions.append(
                RemoteVaultVersion(
                    file_id=str(item["id"]),
                    name=str(item["name"]),
                    modified_at=str(item.get("modifiedTime", "")),
                    sha256_hex=str(item.get("sha256Checksum", "")),
                    size_bytes=int(item.get("size", 0)),
                )
            )
        return versions

    def upload_vault(
        self,
        local_path: Path,
        vault_name: str,
        max_versions: int = 5,
    ) -> RemoteVaultVersion:
        """Upload encrypted `.vault` via multipart upload and prune backups beyond limit."""
        boundary = f"sap_boundary_{uuid.uuid4().hex}"
        metadata = json.dumps({"name": vault_name}).encode("utf-8")
        vault_bytes = local_path.read_bytes()
        body = (
            (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n").encode()
            + metadata
            + (f"\r\n--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n").encode()
            + vault_bytes
            + f"\r\n--{boundary}--\r\n".encode()
        )

        raw = self._request_bytes(
            "POST",
            self._upload_url,
            body=body,
            content_type=f"multipart/related; boundary={boundary}",
        )
        created = json.loads(raw.decode("utf-8"))
        digest = hashlib.sha256(vault_bytes).hexdigest()

        versions = self.list_remote_versions(vault_name)
        for obsolete in versions[max_versions:]:
            encoded_id = urllib.parse.quote(obsolete.file_id, safe="")
            self._request_bytes("DELETE", f"{self._files_url}/{encoded_id}")

        return RemoteVaultVersion(
            file_id=str(created["id"]),
            name=str(created.get("name", vault_name)),
            modified_at=str(created.get("modifiedTime", "")),
            sha256_hex=str(created.get("sha256Checksum", digest)),
            size_bytes=len(vault_bytes),
        )

    def download_vault(self, file_id: str, dest_path: Path) -> None:
        """Download remote `.vault` bytes atomically into ``dest_path``."""
        encoded_id = urllib.parse.quote(file_id, safe="")
        payload = self._request_bytes("GET", f"{self._files_url}/{encoded_id}?alt=media")
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dest_path.parent / f".{dest_path.name}.{uuid.uuid4().hex}.tmp"
        try:
            with tmp_path.open("wb") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, dest_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
