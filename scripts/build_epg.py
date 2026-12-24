#!/usr/bin/env python3
"""Merge Indian XMLTV sources into one rolling 7-day XMLTV guide."""
from __future__ import annotations

import gzip
import tempfile
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Priority is top-to-bottom. A duplicate channel ID is owned by the first
# source that actually has programmes for it in the requested 7-day window.
SOURCES = [
    # Previously selected public provider feeds
    ("JioTV (DebugDyno)", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/jiotv.com.xml.gz"),
    ("Tata Play (DebugDyno)", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/tataplay.com.xml.gz"),
    ("Airtel Xstream (DebugDyno)", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/airtelxstream.in.xml.gz"),
    ("DishTV (DebugDyno)", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/dishtv.in.xml.gz"),
    ("ZEE5 (DebugDyno)", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/zee5.com.xml.gz"),
    # Additional candidate feeds; only those with channel-matched programmes
    # in the live 7-day window are included in the published XMLTV.
    ("Mitthu TV EPG", "https://mitthu786.github.io/tvepg/epg.xml.gz"),
    ("AVKB Jio EPG", "https://avkb.short.gy/jioepg.xml.gz"),
    ("Samsung TV Plus India", "https://i.mjh.nz/SamsungTVPlus/in.xml"),
    ("DishTV English (whythishome)", "https://whythishome.github.io/epg/guides/dishtv.in_en.xml.gz"),
    ("DishTV Hindi (whythishome)", "https://whythishome.github.io/epg/guides/dishtv.in_hi.xml.gz"),
    ("Airtel", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/airtel.xml.gz"),
    ("DishTV (jasonramg)", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/dishtv.xml.gz"),
    ("JioTV (jasonramg)", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/jiotv.xml.gz"),
    ("PlexTV", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/plextv.xml.gz"),
    ("RunnTV", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/runntv.xml.gz"),
    ("SlingTV", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/slingtv.xml.gz"),
    ("SunDirectGO", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/sundirectgo.xml.gz"),
    ("SunNXT", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/sunnxt.xml.gz"),
    ("SwiftTV", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/swifttv.xml.gz"),
    ("Tata Play (jasonramg)", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/tataplay.xml.gz"),
    ("TataPlay Smart", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/tataplaysmart.xml.gz"),
    ("VZY", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/vzy.xml.gz"),
    ("YuppTV", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/yupptv.xml.gz"),
    ("ZEE5 (jasonramg)", "https://raw.githubusercontent.com/jasonramg/iptv-epg/main/epg/zee5.xml.gz"),
]
DAYS = 7
USER_AGENT = "itshj-epg-builder/3.0 (+https://github.com/hj338/itshj-epg)"


def download(url: str, path: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=240) as response, path.open("wb") as out:
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            out.write(block)


def open_xml(path: Path):
    # Accept both .xml and .xml.gz sources, regardless of the filename suffix.
    with path.open("rb") as raw:
        magic = raw.read(2)
    return gzip.open(path, "rb") if magic == b"\x1f\x8b" else path.open("rb")


def local_tag(elem) -> str:
    return elem.tag.rsplit("}", 1)[-1]


def xmltv_time(value: str):
    """Parse XMLTV timestamps with optional timezone and fractional seconds."""
    import re

    s = (value or "").strip()
    m = re.fullmatch(r"(\d{14})(?:\.(\d+))?\s*(Z|[+-]\d{2}:?\d{2})?", s)
    if not m:
        return None
    base, fraction, zone = m.groups()
    try:
        dt = datetime.strptime(base, "%Y%m%d%H%M%S")
        if fraction:
            dt = dt.replace(microsecond=int((fraction + "000000")[:6]))
        if not zone or zone == "Z":
            tz = timezone.utc
        else:
            compact = zone.replace(":", "")
            sign = 1 if compact[0] == "+" else -1
            hours, minutes = int(compact[1:3]), int(compact[3:5])
            if hours > 23 or minutes > 59:
                return None
            tz = timezone(sign * timedelta(hours=hours, minutes=minutes))
        return dt.replace(tzinfo=tz).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def main():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    cutoff = now + timedelta(days=DAYS)
    dist = Path("dist")
    dist.mkdir(exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        channels_part = tmp / "channels.xmlpart"
        programmes_part = tmp / "programmes.xmlpart"
        owners: dict[str, str] = {}
        total_channels = total_programmes = 0
        stats = []

        with channels_part.open("wb") as final_channels, programmes_part.open("wb") as final_programmes:
            for index, (provider, url) in enumerate(SOURCES, 1):
                feed_path = tmp / f"feed-{index}.xml"
                print(f"Fetching {provider}…", flush=True)
                try:
                    download(url, feed_path)
                    feed_channels: dict[str, bytes] = {}
                    programme_spool = tmp / f"programmes-{index}.xmlpart"
                    raw_programmes = valid_programmes = 0

                    with open_xml(feed_path) as stream, programme_spool.open("wb") as spool:
                        context = ET.iterparse(stream, events=("start", "end"))
                        _, root = next(context)
                        for event, elem in context:
                            if event != "end":
                                continue
                            tag = local_tag(elem)
                            if tag == "channel":
                                cid = (elem.attrib.get("id") or "").strip()
                                if cid and cid not in feed_channels:
                                    feed_channels[cid] = ET.tostring(elem, encoding="utf-8")
                                root.remove(elem)
                            elif tag == "programme":
                                raw_programmes += 1
                                cid = (elem.attrib.get("channel") or "").strip()
                                start = xmltv_time(elem.attrib.get("start", ""))
                                stop = xmltv_time(elem.attrib.get("stop", ""))
                                if cid and start and stop and stop > start and stop > now and start < cutoff:
                                    spool.write(cid.encode("utf-8") + b"\t" + ET.tostring(elem, encoding="utf-8") + b"\n")
                                    valid_programmes += 1
                                root.remove(elem)

                    # A stale feed cannot claim IDs and block a later source.
                    eligible = set()
                    with programme_spool.open("rb") as spool:
                        for line in spool:
                            cid = line.split(b"\t", 1)[0].decode("utf-8", "replace")
                            if cid not in owners and cid in feed_channels:
                                eligible.add(cid)

                    for cid in eligible:
                        owners[cid] = provider
                        final_channels.write(feed_channels[cid] + b"\n")
                        total_channels += 1

                    kept = 0
                    with programme_spool.open("rb") as spool:
                        for line in spool:
                            cid, xml = line.rstrip(b"\n").split(b"\t", 1)
                            if cid.decode("utf-8", "replace") in eligible:
                                final_programmes.write(xml + b"\n")
                                kept += 1
                    total_programmes += kept
                    status = "OK" if kept else "SKIPPED (no current programmes)"
                    stats.append((provider, len(eligible), kept, status))
                    print(f"{provider}: {len(eligible)} channels, {kept} programmes (raw={raw_programmes}, valid-in-window={valid_programmes})", flush=True)
                except Exception as exc:
                    stats.append((provider, 0, 0, f"SKIPPED ({type(exc).__name__}: {exc})"))
                    print(f"WARNING: {provider} skipped: {exc}", flush=True)

        if total_channels == 0 or total_programmes == 0:
            raise RuntimeError("All sources returned no usable current EPG data; nothing was published.")

        xml_path = dist / "epg.xml"
        with xml_path.open("wb") as out:
            out.write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
            out.write(b'<tv generator-info-name="itshj India EPG" generator-info-url="https://github.com/hj338/itshj-epg">\n')
            for part in (channels_part, programmes_part):
                with part.open("rb") as src:
                    while True:
                        block = src.read(1024 * 1024)
                        if not block:
                            break
                        out.write(block)
            out.write(b"</tv>\n")

        # Validate the complete merged XML before creating the compressed feed.
        for _, elem in ET.iterparse(xml_path, events=("end",)):
            elem.clear()
        with xml_path.open("rb") as src, gzip.open(dist / "epg.xml.gz", "wb", compresslevel=6) as dst:
            while True:
                block = src.read(1024 * 1024)
                if not block:
                    break
                dst.write(block)

        lines = [
            f"Build UTC: {now.isoformat()}",
            f"Window: {now.isoformat()} to {cutoff.isoformat()}",
            f"Unique channel IDs: {total_channels}",
            f"Programmes: {total_programmes}",
            "",
            "Provider results:",
        ]
        lines.extend(f"{name}: {channels} channels, {programmes} programmes — {status}" for name, channels, programmes, status in stats)
        lines.extend(["", "Note: airtelxstream.in.channels.xml is a channel-list/metadata file, not an XMLTV programme guide; it is not used as a programme source."])
        (dist / "build-info.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"SUCCESS: {total_channels} channels, {total_programmes} programmes", flush=True)


if __name__ == "__main__":
    main()
