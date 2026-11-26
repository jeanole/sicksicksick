"""HTTP client for the agent. The back-end is its only caller (spec section 3)."""

from __future__ import annotations

from typing import Dict, Iterator, List, Optional

import httpx


class AgentUnavailable(Exception):
    """The agent did not answer."""


class AgentRefused(Exception):
    """The agent answered with an error."""

    def __init__(self, status_code: int, body: Dict):
        self.status_code = status_code
        self.body = body
        super().__init__("agent %d: %s" % (status_code, body.get("error", body)))


class AgentClient:
    def __init__(self, base_url: str = "", api_key: str = "", http: Optional[httpx.Client] = None,
                 timeout: float = 15.0):
        # `http` lets tests pass a TestClient that wraps the agent app in-process.
        self.http = http or httpx.Client(base_url=base_url, timeout=timeout)
        self.headers = {"X-API-Key": api_key}

    def _req(self, method: str, path: str, **kw):
        try:
            r = self.http.request(method, path, headers=self.headers, **kw)
        except httpx.HTTPError as e:
            raise AgentUnavailable(str(e))
        if r.status_code >= 400:
            try:
                body = r.json()
            except ValueError:
                body = {"error": r.text}
            raise AgentRefused(r.status_code, body)
        return r

    def status(self) -> Dict:
        return self._req("GET", "/status").json()

    def connect(self) -> Dict:
        return self._req("POST", "/connect").json()

    def disconnect(self) -> Dict:
        return self._req("POST", "/disconnect").json()

    def reset(self) -> Dict:
        return self._req("POST", "/reset").json()

    def close_door(self) -> Dict:
        return self._req("POST", "/door/close").json()

    def pulse_output(self, bit: int, ms: int = 500) -> Dict:
        return self._req("POST", "/outputs/%d/pulse" % int(bit), params={"ms": int(ms)}).json()

    def inspect_template(self, template_file: str) -> Dict:
        return self._req("GET", "/templates/" + template_file).json()

    def make_test_template(self, template_file: str) -> Dict:
        return self._req("POST", "/templates/%s/test" % template_file).json()

    def load_job(self, job_id: str, template_file: str, fields: List[Dict], slots: List[Dict],
                 plate: Optional[Dict] = None, align: Optional[Dict] = None) -> Dict:
        return self._req("POST", "/job", json={"job_id": job_id, "template": template_file, "fields": fields,
                                               "slots": slots, "plate": plate, "align": align}).json()

    def align(self, values: Dict) -> Dict:
        return self._req("POST", "/job/align", json=values).json()

    def unload_job(self) -> Dict:
        return self._req("DELETE", "/job").json()

    def preview(self):
        r = self._req("GET", "/job/preview")
        return r.content, r.headers.get("content-type", "application/octet-stream")

    def preview_start(self) -> Dict:
        return self._req("POST", "/preview/start").json()

    def preview_stop(self) -> Dict:
        return self._req("POST", "/preview/stop").json()

    def mark(self, attempt_id: str) -> Dict:
        return self._req("POST", "/mark", json={"attempt_id": attempt_id}).json()

    def stop(self) -> Dict:
        return self._req("POST", "/stop").json()

    def attempt(self, attempt_id: str, wait: float = 0.0) -> Dict:
        return self._req("GET", "/attempts/" + attempt_id, params={"wait": wait},
                         timeout=wait + 10).json()

    def ack(self, attempt_id: str) -> Dict:
        return self._req("POST", "/attempts/%s/ack" % attempt_id).json()

    def events(self) -> Iterator[str]:
        """Raw SSE lines from the agent."""
        try:
            with self.http.stream("GET", "/events", headers=self.headers, timeout=None) as r:
                for line in r.iter_lines():
                    yield line
        except httpx.HTTPError as e:
            raise AgentUnavailable(str(e))
