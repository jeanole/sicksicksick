"""Answer "who is sickshitserver.local?" on the LAN (multicast DNS, RFC 6762), standard library only.

Office PCs then open http://sickshitserver.local instead of an IP address. Windows 10/11,
macOS, Linux and phones ask for .local names this way by themselves; Windows 7 does not (there
the PC's own name, http://LASERPC, works through Windows name resolution).

Only A records (IPv4) are answered. The address given is the laser PC's address on the network
card the question came in on (found by asking the routing table which local address reaches
the asker), so a PC with several cards (WLAN, LAN, WSL, VPN) still answers with one that works.

Answers go out from port 5353, the socket the questions come in on: RFC 6762 section 6 says a
response from any other port must be ignored, and Linux (Avahi, systemd-resolved) and macOS do.
"""

import logging
import random
import socket
import struct
import threading
import time
from typing import List, Optional, Set, Tuple

log = logging.getLogger("laserportal.mdns")

GROUP, PORT = "224.0.0.251", 5353
TYPE_A, TYPE_ANY, CLASS_IN = 1, 255, 1
TTL = 120


def encode_name(name: str) -> bytes:
    out = b""
    for label in name.strip(".").split("."):
        raw = label.encode("utf-8")
        out += bytes([len(raw)]) + raw
    return out + b"\x00"


def read_name(data: bytes, pos: int) -> Tuple[str, int]:
    """A domain name at POS (with compression pointers); returns it and the position after it."""
    labels, jumps, end = [], 0, None
    while True:
        if pos >= len(data):
            raise ValueError("name runs past the packet")
        n = data[pos]
        if n == 0:
            pos += 1
            break
        if n & 0xC0 == 0xC0:  # pointer
            if pos + 1 >= len(data):
                raise ValueError("cut pointer")
            if end is None:
                end = pos + 2
            pos = ((n & 0x3F) << 8) | data[pos + 1]
            jumps += 1
            if jumps > 20:
                raise ValueError("pointer loop")
            continue
        labels.append(data[pos + 1:pos + 1 + n].decode("utf-8", "replace"))
        pos += 1 + n
    return ".".join(labels), (end if end is not None else pos)


def parse_questions(data: bytes) -> Tuple[int, int, List[Tuple[str, int, int]]]:
    """(id, flags, [(name, type, class)]) of a DNS message."""
    if len(data) < 12:
        raise ValueError("short packet")
    qid, flags, qd = struct.unpack("!HHH", data[:6])
    pos, questions = 12, []
    for _ in range(qd):
        name, pos = read_name(data, pos)
        qtype, qclass = struct.unpack("!HH", data[pos:pos + 4])
        pos += 4
        questions.append((name, qtype, qclass))
    return qid, flags, questions


TYPE_AAAA, TYPE_NSEC = 28, 47


def answer_packet(name: str, ip: str, ttl: int = TTL, qid: int = 0, question: bool = False,
                  only_ipv4: bool = False) -> bytes:
    """Authoritative response with one A record. QUESTION repeats it (legacy unicast replies).

    ONLY_IPV4 adds, as additional record, an NSEC saying the name has an A record and nothing
    else (RFC 6762 6.1). Without it Windows waits for an IPv6 answer that never comes: a
    browser's lookup took 2.7 s instead of 1.2 s on this PC (measured).
    """
    qname = encode_name(name)
    header = struct.pack("!HHHHHH", qid, 0x8400, 1 if question else 0, 1, 0, 1 if only_ipv4 else 0)
    q = qname + struct.pack("!HH", TYPE_A, CLASS_IN) if question else b""
    cls = CLASS_IN if question else (0x8000 | CLASS_IN)  # cache-flush bit only on multicast
    rr = qname + struct.pack("!HHIH", TYPE_A, cls, ttl, 4) + socket.inet_aton(ip)
    if only_ipv4:
        rdata = qname + b"\x00\x01\x40"  # next name = itself; type bitmap: window 0, 1 byte, A only
        rr += qname + struct.pack("!HHIH", TYPE_NSEC, cls, ttl, len(rdata)) + rdata
    return header + q + rr


def local_ipv4() -> List[str]:
    """This PC's IPv4 addresses, without loopback and link-local (169.254.x.x)."""
    found = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith(("127.", "169.254.")) and ip not in found:
                found.append(ip)
    except OSError:
        pass
    return found


def address_towards(peer: str) -> Optional[str]:
    """The local address the routing table uses to reach PEER (no packet is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((peer, 9))
        ip = s.getsockname()[0]
        return None if ip.startswith(("127.", "0.")) else ip
    except OSError:
        return None
    finally:
        s.close()


class Responder:
    """Answers NAME.local with this PC's address. start() / stop(); runs in a daemon thread."""

    def __init__(self, name: str):
        self.host = name.strip().strip(".").lower()
        if self.host.endswith(".local"):
            self.host = self.host[:-6]
        self.fqdn = self.host + ".local"
        self._sock: Optional[socket.socket] = None
        self._out: Optional[socket.socket] = None  # only if sending from port 5353 fails
        self._send_lock = threading.Lock()  # IP_MULTICAST_IF and the send that uses it go together
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.joined: Set[str] = set()

    def start(self) -> "Responder":
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # Windows' own mDNS client also uses 5353
        s.bind(("", PORT))
        for ip in local_ipv4() or ["0.0.0.0"]:
            try:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                             socket.inet_aton(GROUP) + socket.inet_aton(ip))
                self.joined.add(ip)
            except OSError as e:
                log.debug("mdns: cannot join on %s: %s", ip, e)
        if not self.joined:
            s.close()
            raise OSError("could not join the mDNS group on any network card")
        s.settimeout(1.0)
        try:
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        except OSError as e:
            log.debug("mdns: cannot set the multicast TTL: %s", e)
        self._sock = s
        self._out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        self._out.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        self._thread = threading.Thread(target=self._run, name="mdns", daemon=True)
        self._thread.start()
        self.announce()
        log.info("mdns: answering %s on %s", self.fqdn, ", ".join(sorted(self.joined)))
        return self

    def announce(self, ttl: int = TTL) -> None:
        """Unsolicited answer on every card (RFC 6762 8.3); TTL 0 = goodbye."""
        for ip in sorted(self.joined):
            if ip == "0.0.0.0":
                continue
            self._send_multicast(answer_packet(self.fqdn, ip, ttl), ip)

    def stop(self) -> None:
        if self._sock is None:
            return
        try:
            self.announce(ttl=0)  # tell caches the name is gone
        except OSError:
            pass
        self._stop.set()
        if self._thread:
            self._thread.join(3)
        for s in (self._sock, self._out):
            try:
                s.close()
            except OSError:
                pass
        self._sock = None

    def _send(self, packet: bytes, addr: Tuple[str, int], via_ip: Optional[str] = None) -> None:
        """Send from port 5353 (RFC 6762 6: other ports are ignored by Linux and macOS). Should
        that socket refuse, from the spare socket, as before: Windows' resolver takes that too."""
        with self._send_lock:
            for sock in (self._sock, self._out):
                if sock is None:
                    continue
                try:
                    if via_ip is not None:
                        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(via_ip))
                    sock.sendto(packet, addr)
                    return
                except OSError as e:
                    log.debug("mdns: send to %s via %s failed: %s", addr[0], via_ip or "-", e)

    def _send_multicast(self, packet: bytes, via_ip: str) -> None:
        self._send(packet, (GROUP, PORT), via_ip)

    REJOIN_SECONDS = 30.0

    def rejoin(self) -> List[str]:
        """Join the group on network cards that have an address now but did not at start (DHCP not
        done at logon, cable plugged in later, a new address). Returns the addresses added."""
        added = []
        for ip in local_ipv4():
            if ip in self.joined:
                continue
            try:
                self._sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                                      socket.inet_aton(GROUP) + socket.inet_aton(ip))
            except OSError as e:
                log.debug("mdns: cannot join on %s: %s", ip, e)
                continue
            self.joined.add(ip)
            added.append(ip)
            self._send_multicast(answer_packet(self.fqdn, ip, TTL), ip)
        if added:
            log.info("mdns: now also answering on %s", ", ".join(added))
        return added

    def _run(self) -> None:
        next_rejoin = time.time() + self.REJOIN_SECONDS
        while not self._stop.is_set():
            if time.time() >= next_rejoin:
                next_rejoin = time.time() + self.REJOIN_SECONDS
                try:
                    self.rejoin()
                except Exception as e:  # noqa: BLE001 - answering on the known cards goes on
                    log.debug("mdns: rejoin failed: %s", e)
            try:
                data, (src, sport) = self._sock.recvfrom(9000)
            except socket.timeout:
                continue
            except OSError:
                if self._stop.is_set():
                    return
                time.sleep(0.5)
                continue
            try:
                self.handle(data, src, sport)
            except Exception as e:  # a malformed packet must never stop the responder
                log.debug("mdns: ignored packet from %s: %s", src, e)

    def handle(self, data: bytes, src: str, sport: int) -> None:
        qid, flags, questions = parse_questions(data)
        if flags & 0x8000:  # a response, not a question
            return
        for name, qtype, qclass in questions:
            if name.lower().rstrip(".") != self.fqdn or qtype not in (TYPE_A, TYPE_ANY, TYPE_AAAA):
                continue
            ip = address_towards(src) or next(iter(sorted(self.joined)), None)
            if not ip or ip == "0.0.0.0":
                return
            if sport != PORT:  # legacy unicast query (RFC 6762 6.7): reply to it directly, with its id
                if qtype != TYPE_AAAA:  # nothing to say about IPv6 in that old format
                    self._send(answer_packet(self.fqdn, ip, 10, qid, question=True), (src, sport))
                return
            time.sleep(random.uniform(0.02, 0.12))  # RFC 6762 6: small random delay for shared answers
            shared = answer_packet(self.fqdn, ip, only_ipv4=True)  # also the answer to an IPv6 question
            self._send_multicast(shared, ip)
            if qclass & 0x8000:  # QU bit: the asker also wants a direct answer
                self._send(shared, (src, sport))
            return
