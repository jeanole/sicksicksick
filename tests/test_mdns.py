"""sickshitserver.local on the LAN (mDNS), the addresses shown, and the firewall rules of install."""

import socket
import struct
import time
import uuid

import pytest

from laserportal import launcher, mdns, winfw
from laserportal.app_config import AppConfig


def query(name: str, qid: int = 0x1234, qtype: int = mdns.TYPE_A, qu: bool = False) -> bytes:
    return (struct.pack("!HHHHHH", qid, 0, 1, 0, 0, 0) + mdns.encode_name(name)
            + struct.pack("!HH", qtype, mdns.CLASS_IN | (0x8000 if qu else 0)))


def a_record(packet: bytes):
    """(name, ip, ttl) of the first answer in a response."""
    qid, flags, qd, an = struct.unpack("!HHHH", packet[:8])
    assert flags & 0x8000 and an == 1
    pos = 12
    for _ in range(qd):
        _n, pos = mdns.read_name(packet, pos)
        pos += 4
    name, pos = mdns.read_name(packet, pos)
    rtype, _cls, ttl, rdlen = struct.unpack("!HHIH", packet[pos:pos + 10])
    assert rtype == mdns.TYPE_A and rdlen == 4
    return name, socket.inet_ntoa(packet[pos + 10:pos + 14]), ttl, qid


def test_names_and_packets_round_trip():
    assert mdns.parse_questions(query("SickShitServer.local"))[2] == [("SickShitServer.local", 1, 1)]
    name, ip, ttl, _ = a_record(mdns.answer_packet("sickshitserver.local", "192.168.1.100"))
    assert (name, ip, ttl) == ("sickshitserver.local", "192.168.1.100", 120)
    # compression pointer: the second question points back at the first name
    pkt = (struct.pack("!HHHHHH", 1, 0, 2, 0, 0, 0) + mdns.encode_name("a.local") + struct.pack("!HH", 1, 1)
           + b"\xc0\x0c" + struct.pack("!HH", 1, 1))
    assert [q[0] for q in mdns.parse_questions(pkt)[2]] == ["a.local", "a.local"]
    with pytest.raises(ValueError):
        mdns.parse_questions(struct.pack("!HHHHHH", 1, 0, 1, 0, 0, 0) + b"\xc0\x0c")  # pointer to itself


class FakeOut:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def setsockopt(self, *a):
        pass

    def sendto(self, data, addr):
        if self.fail:
            raise OSError("simulated send failure")
        self.sent.append((data, addr))


def responder(monkeypatch):
    r = mdns.Responder("SickShitServer.local")  # case and .local do not matter
    r._sock = FakeOut()  # the port-5353 socket: every answer goes out from it
    r._out = FakeOut(fail=True)
    r.joined = {"192.168.1.100"}
    multicast = []
    monkeypatch.setattr(r, "_send_multicast", lambda pkt, via: multicast.append((pkt, via)))
    monkeypatch.setattr(mdns, "address_towards", lambda peer: "192.168.1.100")
    return r, multicast


def test_answers_only_its_own_name(monkeypatch):
    r, multicast = responder(monkeypatch)
    assert r.fqdn == "sickshitserver.local"
    r.handle(query("other.local"), "192.168.1.20", 5353)
    r.handle(mdns.answer_packet("sickshitserver.local", "10.0.0.9"), "192.168.1.20", 5353)  # someone's answer
    r.handle(query("sickshitserver.local", qtype=28), "192.168.1.20", 50000)  # legacy AAAA: nothing to say
    assert multicast == [] and r._sock.sent == []
    r.handle(query("SICKSHITSERVER.local"), "192.168.1.20", 5353)  # names are case-insensitive
    assert len(multicast) == 1 and a_record(multicast[0][0])[1] == "192.168.1.100"


def test_ipv6_question_gets_the_ipv4_address_and_ipv4_only(monkeypatch):
    """Else Windows waits for an IPv6 answer: 2.7 s per lookup instead of 1.2 s (measured)."""
    r, multicast = responder(monkeypatch)
    r.handle(query("sickshitserver.local", qtype=28), "192.168.1.20", 5353)
    (pkt, _via), = multicast
    assert a_record(pkt)[1] == "192.168.1.100"  # the A record is the answer ...
    assert struct.unpack("!H", pkt[10:12])[0] == 1  # ... with one additional record:
    nsec_at = pkt.rindex(mdns.encode_name("sickshitserver.local") + struct.pack("!H", mdns.TYPE_NSEC))
    assert pkt.endswith(b"\x00\x01\x40")  # an NSEC whose type bitmap lists A only
    assert nsec_at > 12


def test_legacy_and_qu_questions_get_a_direct_answer(monkeypatch):
    r, multicast = responder(monkeypatch)
    r.handle(query("sickshitserver.local", qid=0xBEEF), "192.168.1.20", 50123)  # not from port 5353
    (pkt, addr), = r._sock.sent
    name, ip, ttl, qid = a_record(pkt)
    assert addr == ("192.168.1.20", 50123) and qid == 0xBEEF and ip == "192.168.1.100" and ttl <= 10
    assert multicast == []
    r._sock.sent.clear()
    r.handle(query("sickshitserver.local", qu=True), "192.168.1.20", 5353)
    assert len(multicast) == 1 and r._sock.sent[0][1] == ("192.168.1.20", 5353)


def test_answers_fall_back_to_the_spare_socket():
    """Should port 5353 refuse to send, answer as before from the spare socket (Windows takes that)."""
    r = mdns.Responder("sickshitserver")
    r._sock, r._out = FakeOut(fail=True), FakeOut()
    r._send_multicast(b"x", "192.168.1.100")
    assert r._out.sent == [(b"x", (mdns.GROUP, mdns.PORT))]


def test_real_question_over_the_network():
    """A responder on this PC, asked like 'nslookup' does (one-shot query from a random port)."""
    name = "sss-test-%s" % uuid.uuid4().hex[:8]
    try:
        r = mdns.Responder(name).start()
    except OSError as e:
        pytest.skip("no multicast here: %s" % e)
    try:
        ip = sorted(r.joined)[0]
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
        s.settimeout(0.5)
        s.bind((ip, 0))
        asked_from = []
        real_handle = r.handle
        r.handle = lambda data, src, sport: (asked_from.append(src), real_handle(data, src, sport))
        got = sport = None
        for _ in range(6):
            s.sendto(query(name + ".local", qid=77), (mdns.GROUP, mdns.PORT))
            end = time.time() + 0.5
            while time.time() < end and got is None:
                try:
                    data, (_src, sport) = s.recvfrom(2048)
                except socket.timeout:
                    break
                if struct.unpack("!H", data[:2])[0] == 77 and data[2] & 0x80:
                    got = a_record(data)
            if got:
                break
        s.close()
        assert got, "no answer to %s.local" % name
        assert got[0] == name + ".local"
        # The address the routing table uses towards the asker (where the hostname resolves only
        # to 127.0.0.1, joined is just 0.0.0.0), and one of this PC's own addresses.
        want = mdns.address_towards(asked_from[-1]) or sorted(r.joined)[0]
        assert got[1] == want and got[1] != "0.0.0.0"
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.bind((got[1], 0))  # only a local address can be bound
        finally:
            probe.close()
        assert sport == mdns.PORT, "answer sent from port %s, not 5353 (RFC 6762 6)" % sport
    finally:
        r.stop()


def test_lan_addresses_shown():
    host = socket.gethostname()
    assert launcher.lan_urls("127.0.0.1", 8700, "sickshitserver") == []  # station only
    assert launcher.lan_urls("0.0.0.0", 8700, "SickShitServer") == [
        "http://sickshitserver.local:8700", "http://%s:8700" % host]
    assert launcher.lan_urls("0.0.0.0", 8700, "") == ["http://%s:8700" % host]
    # port 80 (the default): no number in the address
    assert launcher.lan_urls("0.0.0.0", 80, "sickshitserver") == ["http://sickshitserver.local", "http://%s" % host]
    assert launcher.web_url("127.0.0.1", 80) == "http://127.0.0.1"
    assert launcher.web_url("127.0.0.1", 443, "https") == "https://127.0.0.1"
    assert launcher.web_url("127.0.0.1", 80, "https") == "https://127.0.0.1:80"


def test_port_80_is_the_default_and_can_be_changed(tmp_path):
    p = str(tmp_path / "sickshitserver.json")
    AppConfig.write_default(p)
    assert AppConfig.load(p).portal().port == 80
    from laserportal import station_setup

    station_setup.save_settings(p, {"station.port": "8700"})
    assert AppConfig.load(p).portal().port == 8700


def test_a_taken_port_gives_a_clear_message(monkeypatch):
    """Port 80 may be taken (IIS ...): say what to do instead of a bare socket error."""
    import sys

    if sys.platform == "win32":  # serve() only makes a tray icon on Windows (the module is Windows-only)
        import laserportal.tray as tray_mod

        monkeypatch.setattr(tray_mod, "TrayIcon", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no tray")))
    blocker = socket.socket()
    blocker.bind(("127.0.0.1", 0))
    blocker.listen(1)
    port = blocker.getsockname()[1]
    try:
        with pytest.raises(SystemExit) as e:
            launcher.serve(lambda *a: None, "127.0.0.1", port, launcher.web_url("127.0.0.1", port), log_level="warning")
        assert "Port %d is already in use" % port in str(e.value) and "station.port" in str(e.value)
    finally:
        blocker.close()


def test_name_is_on_by_default_and_can_be_switched_off(tmp_path):
    p = str(tmp_path / "sickshitserver.json")
    AppConfig.write_default(p)  # what init writes
    assert AppConfig.load(p).portal().mdns_name == "sickshitserver"
    assert AppConfig(p, {}).portal().mdns_name == "sickshitserver"  # a 0.1.0 file without the setting
    assert AppConfig(p, {"station": {"mdns_name": ""}}).portal().mdns_name == ""


def test_firewall_rules_open_only_what_is_needed():
    lines = winfw.rule_commands(8700, True, r"C:\SickShitServer\sickshitserver.exe")
    adds = [l for l in lines if " add rule " in l]
    assert len(adds) == 2
    assert 'name="SickShitServer portal"' in adds[0] and "protocol=TCP localport=8700" in adds[0]
    assert 'name="SickShitServer name (mDNS)"' in adds[1] and "protocol=UDP localport=5353" in adds[1]
    for a in adds:
        assert "dir=in action=allow" in a and "profile=private,domain" in a
        assert r'program="C:\SickShitServer\sickshitserver.exe"' in a
    assert [l for l in winfw.rule_commands(8800, False, None) if " add rule " in l] == [
        'netsh advfirewall firewall add rule name="SickShitServer portal" dir=in action=allow protocol=TCP '
        'localport=8800 profile=private,domain']
    assert all("delete rule" in l for l in winfw.delete_commands())
