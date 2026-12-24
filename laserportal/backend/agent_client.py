"""HTTP client for the agent. The back-end is its only caller (spec section 3)."""

from __future__ import annotations

from typing import Dict, Iterator, List, Optional

import httpx


class AgentUnavailable(Exception):
    """The agent did not answer."""


class AgentRefused(Exception):
    """The agent answered with an error."""

    def __init__(self, status_code: int, body):
        self.status_code = status_code
        # Always a dict: callers read body.get("error") / body.get("detail").
        self.body = body if isinstance(body, dict) else {"error": str(body)}
        super().__init__("agent %d: %s" % (status_code, self.body.get("error", self.body)))


class AgentClient:
    def __init__(self, base_url: str = "", api_key: str = "", http: Optional[httpx.Client] = None,
                 timeout: float = 15.0):
        # `http` lets tests pass a TestClient that wraps the agent app in-process.
        # trust_env off: the agent is on this PC (127.0.0.1). With it on, httpx takes the proxy from
        # the environment or the Windows settings, where "bypass for local addresses" is not seen,
        # and every call to the agent would go to the company's proxy.
        self.http = http or httpx.Client(base_url=base_url, timeout=timeout, trust_env=False)
        self.headers = {"X-API-Key": api_key}

    def _req(self, method: str, path: str, **kw):
        try:
            r = self.http.request(method, path, headers=self.headers, **kw)
        except httpx.HTTPError as e:
            raise AgentUnavailable(str(e))
        except ValueError as e:  # NaN or infinity is no JSON
            raise AgentRefused(422, {"error": "not a usable number: %s" % e})
        if r.status_code >= 400:
            try:
                body = r.json()
            except ValueError:
                body = {"error": r.text}
            raise AgentRefused(r.status_code, body)
        return r

    def _json(self, method: str, path: str, **kw) -> Dict:
        """The answer as a JSON object. Anything else (another program on the agent's port, an empty
        or cut-off answer) counts as the agent not answering, not as a crash of the caller."""
        r = self._req(method, path, **kw)
        try:
            body = r.json()
        except ValueError:
            raise AgentUnavailable("not a JSON answer from %s %s" % (method, path))
        if not isinstance(body, dict):
            raise AgentUnavailable("unexpected answer from %s %s" % (method, path))
        return body

    def status(self) -> Dict:
        return self._json("GET", "/status")

    def connect(self) -> Dict:
        return self._json("POST", "/connect")

    def disconnect(self) -> Dict:
        return self._json("POST", "/disconnect")

    def reset(self) -> Dict:
        return self._json("POST", "/reset")

    def close_door(self) -> Dict:
        return self._json("POST", "/door/close")

    def watch_inputs(self, seconds: float = 120.0) -> Dict:
        return self._json("POST", "/inputs/watch", params={"seconds": float(seconds)})

    def set_io_signals(self, signals: Dict) -> Dict:
        return self._json("PUT", "/io-signals", json={"signals": signals})

    def outputs_off(self) -> Dict:
        return self._json("POST", "/outputs/off")

    def pulse_output(self, bit: int, ms: int = 500) -> Dict:
        return self._json("POST", "/outputs/%d/pulse" % int(bit), params={"ms": int(ms)})

    def inspect_template(self, template_file: str, name_texts: bool = False) -> Dict:
        if not name_texts:
            return self._json("GET", "/templates/" + template_file)
        return self._json("POST", "/templates/%s/inspect" % template_file, params={"name_texts": True},
                          timeout=60)

    def import_file(self, base_file: str, source_file: str, out_file: str, name: str, x: float, y: float,
                    align: int, ratio: float, pen: int, hatch: bool) -> Dict:
        return self._json("POST", "/templates/%s/import" % base_file, timeout=90,
                          json={"source": source_file, "out": out_file, "name": name, "x": x, "y": y,
                                "align": align, "ratio": ratio, "pen": pen, "hatch": hatch})

    def edit_template(self, base_file: str, out_file: str, ops: List[Dict]) -> Dict:
        return self._json("POST", "/templates/%s/edit" % base_file, timeout=90, json={"out": out_file, "ops": ops})

    def lay_template(self, template_file: str, texts: List[Dict]) -> Dict:
        return self._json("POST", "/templates/%s/lay" % template_file, timeout=90, json={"texts": texts})

    def make_test_template(self, template_file: str) -> Dict:
        return self._json("POST", "/templates/%s/test" % template_file)

    def load_job(self, job_id: str, template_file: str, fields: List[Dict], slots: List[Dict],
                 plate: Optional[Dict] = None, align: Optional[Dict] = None) -> Dict:
        return self._json("POST", "/job", json={"job_id": job_id, "template": template_file, "fields": fields,
                                               "slots": slots, "plate": plate, "align": align})

    def set_pens(self, pens: Dict) -> Dict:
        return self._json("POST", "/job/pens", json={"pens": pens})

    def align(self, values: Dict) -> Dict:
        return self._json("POST", "/job/align", json=values)

    def unload_job(self) -> Dict:
        return self._json("DELETE", "/job")

    def preview(self):
        r = self._req("GET", "/job/preview")
        return r.content, r.headers.get("content-type", "application/octet-stream")

    def preview_start(self, mode: Optional[str] = None, entity: Optional[str] = None) -> Dict:
        """Red light on; while on, switch its mode ("frame", "contour") or object ("" = all)."""
        if mode is None and entity is None:
            return self._json("POST", "/preview/start")
        return self._json("POST", "/preview/start", json={"mode": mode, "entity": entity})

    def preview_stop(self) -> Dict:
        return self._json("POST", "/preview/stop")

    def preview_box(self, box) -> Dict:
        """Red light on a box of the field [x0, y0, x1, y1] mm, job or not; off with preview_stop."""
        return self._json("POST", "/preview/box", json={"box": [float(v) for v in box]})

    def mark(self, attempt_id: str, entity: Optional[str] = None, stop_seq: Optional[int] = None) -> Dict:
        body = {"attempt_id": attempt_id}
        if entity:
            body["entity"] = entity
        if stop_seq is not None:   # the agent refuses when Stop was pressed since this count was read
            body["stop_seq"] = stop_seq
        # Before it fires, the agent may wait for the command lock (call_timeout + 10 s), for the door
        # (its stuck time) and for the start condition (mark_input_wait): well past the default 15 s.
        # Timing out here would tell the operator "not reachable" about a mark that then happens.
        return self._json("POST", "/mark", json=body, timeout=120)

    def set_pens_off(self, pens: List[int]) -> Dict:
        return self._json("POST", "/job/pens-off", json={"pens": list(pens)})

    def refresh_board(self) -> Dict:
        return self._json("POST", "/board/refresh")

    def fonts(self) -> Dict:
        return self._json("GET", "/fonts")

    def test_burn(self, kind: str, params: Dict) -> Dict:
        return self._json("POST", "/test-burn", json={"kind": kind, "params": params}, timeout=150)

    def cycle_hold(self, on: bool) -> Dict:
        return self._json("POST", "/cycle-hold", params={"on": on})

    def stop(self) -> Dict:
        return self._json("POST", "/stop")

    def attempt(self, attempt_id: str, wait: float = 0.0) -> Dict:
        return self._json("GET", "/attempts/" + attempt_id, params={"wait": wait},
                         timeout=wait + 10)

    def ack(self, attempt_id: str) -> Dict:
        return self._json("POST", "/attempts/%s/ack" % attempt_id)

    def events(self) -> Iterator[str]:
        """Raw SSE lines from the agent."""
        try:
            with self.http.stream("GET", "/events", headers=self.headers, timeout=None) as r:
                for line in r.iter_lines():
                    yield line
        except httpx.HTTPError as e:
            raise AgentUnavailable(str(e))
